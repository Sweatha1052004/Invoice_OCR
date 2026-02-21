"""
Structured extraction of invoice fields from OCR text using Ollama LLM.
Returns parsed fields, line items, and per-field confidence scores.
"""
import json
import re
from typing import Any, Dict, List, Optional

import ollama

# Default model; can be overridden
OLLAMA_MODEL = "llama3.2"  # or "mistral", "llama3.1" etc.


EXTRACTION_PROMPT = """You are an expert at extracting structured data from invoice OCR text.

Given the following raw OCR text from a scanned invoice, extract the fields below and return a single valid JSON object only (no markdown, no explanation).

Required JSON structure:
{{
  "invoice_number": "<string or null>",
  "invoice_date": "<YYYY-MM-DD or null>",
  "supplier_gst_number": "<string or null>",
  "bill_to_gst_number": "<string or null>",
  "po_number": "<string or null>",
  "shipping_address": "<string or null>",
  "seal_and_sign_present": true or false,
  "no_items": <integer>,
  "line_items": [
    {{
      "description": "<string>",
      "hsn_sac": "<string or null>",
      "quantity": <number>,
      "unit_price": <number>,
      "total_amount": <number>,
      "serial_number": "<string or null>"
    }}
  ],
  "subtotal": <number or null>,
  "discount": <number or null>,
  "gst": <number or null>,
  "final_total": <number or null>,
  "field_confidence": {{
    "invoice_number": <0-1>,
    "invoice_date": <0-1>,
    "supplier_gst_number": <0-1>,
    "bill_to_gst_number": <0-1>,
    "po_number": <0-1>,
    "shipping_address": <0-1>,
    "seal_and_sign_present": <0-1>
  }},
  "line_item_confidence": [
    {{ "description": <0-1>, "hsn_sac": <0-1>, "quantity": <0-1>, "unit_price": <0-1>, "total_amount": <0-1>, "serial_number": <0-1> }}
  ]
}}

Rules:
- Extract every value that appears in the text. Do not use null if the information is present.
- Look for labels like "Invoice No", "Date", "GST", "PO", "Shipping", "Subtotal", "Total" and use the value next to them.
- invoice_date: convert any date format to YYYY-MM-DD.
- Use null only for fields that truly do not appear. For numbers use numeric values, not strings.
- seal_and_sign_present: true if text mentions stamp/signature or the document is an invoice (usually has one).
- field_confidence: use 0.9 or 1.0 when you clearly see the value in the text.
- line_items: one object per product/line; quantity, unit_price, total_amount as numbers.

OCR text:
---
{ocr_text}
---

Output only the JSON object, nothing else."""


def _fix_json_string(s: str) -> str:
    """Remove trailing commas and other common invalid JSON that LLMs produce."""
    # Trailing commas before ] or }
    s = re.sub(r",\s*([}\]])", r"\1", s)
    return s


def _parse_json_from_response(content: str) -> Optional[Dict[str, Any]]:
    """Extract JSON object from LLM response (may be wrapped in markdown)."""
    content = content.strip()
    # Remove markdown code block if present
    if "```json" in content:
        start = content.index("```json") + 7
        end = content.index("```", start) if "```" in content[start:] else len(content)
        content = content[start:end]
    elif "```" in content:
        start = content.index("```") + 3
        end = content.index("```", start) if "```" in content[start:] else len(content)
        content = content[start:end]
    # Find first { and last }
    try:
        first = content.index("{")
        last = content.rindex("}")
        json_str = content[first : last + 1]
        json_str = _fix_json_string(json_str)
        return json.loads(json_str)
    except (ValueError, json.JSONDecodeError):
        return None


def extract_with_ollama(ocr_text: str, model: str = OLLAMA_MODEL) -> Dict[str, Any]:
    """
    Send OCR text to Ollama and parse structured invoice JSON.
    Falls back to minimal structure if parsing fails.
    """
    prompt = EXTRACTION_PROMPT.format(ocr_text=ocr_text[:12000])  # cap length
    try:
        response = ollama.chat(model=model, messages=[{"role": "user", "content": prompt}])
        content = response.get("message", {}).get("content", "")
        data = _parse_json_from_response(content)
    except Exception:
        data = None

    if not data or not isinstance(data, dict):
        return _fallback_extraction(ocr_text)

    try:
        # Normalize types
        data.setdefault("field_confidence", {})
        data.setdefault("line_item_confidence", [])
        data.setdefault("line_items", [])
        if not isinstance(data.get("line_items"), list):
            data["line_items"] = []
        for key in ["invoice_number", "invoice_date", "supplier_gst_number", "bill_to_gst_number",
                    "po_number", "shipping_address"]:
            data[key] = data.get(key) if data.get(key) is not None else None
        for key in ["subtotal", "discount", "gst", "final_total"]:
            val = data.get(key)
            if val is not None and not isinstance(val, (int, float)):
                try:
                    data[key] = float(re.sub(r"[^\d.]", "", str(val))) if str(val).strip() else None
                except (ValueError, TypeError):
                    data[key] = None
        for row in data["line_items"]:
            if not isinstance(row, dict):
                continue
            for k in ["quantity", "unit_price", "total_amount"]:
                v = row.get(k)
                if v is not None and not isinstance(v, (int, float)):
                    try:
                        row[k] = float(re.sub(r"[^\d.]", "", str(v))) if str(v).strip() else 0.0
                    except (ValueError, TypeError):
                        row[k] = 0.0
        data["no_items"] = len(data["line_items"])
        # Fill any missing fields from rule-based extraction on OCR text
        data = _merge_rule_based(data, ocr_text)
    except Exception:
        return _fallback_extraction(ocr_text)
    return data


def _extract_fields_from_text(ocr_text: str) -> Dict[str, Any]:
    """
    Rule-based extraction from raw OCR text. Used to fill in fields the LLM missed.
    """
    text = ocr_text or ""
    out = {}

    # Invoice number: INV-xxx, Invoice No: xxx, etc. (capture value after colon, not label words)
    m = re.search(r"(?:invoice\s*no\.?|inv\.?|id\.?|tnvoice\s*no\.?)\s*(?:number\s*|#)?[:;\-\s\]]+([A-Z0-9\-/]+)", text, re.I)
    if m:
        out["invoice_number"] = m.group(1).strip()
    if not out.get("invoice_number"):
        m = re.search(r"\b(INV[-]?\d+[A-Z0-9\-/]*)\b", text, re.I)
        if m:
            out["invoice_number"] = m.group(1).strip()

    # Date: DD/MM/YYYY, DD-MM-YYYY, YYYY-MM-DD, or "Date: 15-02-2024"
    for pat in [
        r"(?:date|invoice\s*date|tnvoice\s*date)\s*[:;\-\s\]]*(\d{1,2})[-/.]?(\d{1,2})[-/.]?(\d{4})",
        r"(?:date|invoice\s*date|tnvoice\s*date)\s*[:;\-\s\]]*(\d{4})[-/.]?(\d{1,2})[-/.]?(\d{1,2})",
        r"\b(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})\b",
        r"\b(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})\b",
    ]:
        m = re.search(pat, text, re.I)
        if m:
            g = m.groups()
            if len(g[0]) == 4:  # year first
                out["invoice_date"] = f"{g[0]}-{g[1].zfill(2)}-{g[2].zfill(2)}"
            else:
                out["invoice_date"] = f"{g[2]}-{g[1].zfill(2)}-{g[0].zfill(2)}"
            break

    # Indian GST number: 2 digits + 2 letters + 10 alphanumeric (e.g. 29AABCT1332L1ZV)
    gst_pat = r"\b(\d{2}[A-Z]{2}[A-Z0-9]{10,15})\b"
    gst_matches = re.findall(gst_pat, text, re.I)
    
    # Check for direct GSTIN labels as a fallback (some OCR merges letters)
    gst_labeled = re.findall(r"(?:GSTIN|GST)\s*[:;\-\s#\[\]]*([A-Z0-9]{10,20})", text, re.I)
    if gst_labeled:
        gst_matches.extend(gst_labeled)

    # Check for raw 12-16 digit patterns that might be GSTs but not phones
    raw_digits = re.findall(r"(?<!\+)\b([0-9]{12,16})\b", text)
    gst_matches.extend(raw_digits)

    phones = re.findall(r"(?:Phone|Ph|Mob|Mobile).*?([0-9+\-\s]{10,16})", text, re.I)
    cleaned_phones = [re.sub(r"[^\d]", "", p) for p in phones]
    
    final_gsts = []
    for g in gst_matches:
        if g not in cleaned_phones and g not in final_gsts:
            final_gsts.append(g)

    if len(final_gsts) >= 2:
        out["supplier_gst_number"] = final_gsts[0]
        out["bill_to_gst_number"] = final_gsts[1]
    elif len(final_gsts) == 1:
        out["supplier_gst_number"] = final_gsts[0]

    # PO number: PO-xxx, P.O. Number: xxx (capture value after colon)
    m = re.search(r"P\.?O\.?\s*(?:number\s*|#)?[:;\-\s]+([A-Z0-9\-/]{3,})", text, re.I)
    if m:
        out["po_number"] = m.group(1).strip()
    if not out.get("po_number"):
        m = re.search(r"(?:order\s*#?|purchase\s*order)\s*[:;\-\s]+([A-Z0-9\-/]+)", text, re.I)
        if m:
            out["po_number"] = m.group(1).strip()
    if not out.get("po_number"):
        m = re.search(r"\b(PO[-]?\d+[A-Z0-9\-/]*)\b", text, re.I)
        if m:
            out["po_number"] = m.group(1).strip()
    if not out.get("po_number"):
        # Explicit fallback if user treats Phone number as PO Number in this context
        m = re.search(r"(?:Phone|Ph|Mob|Mobile).*?([+0-9\s-]{10,16})", text, re.I)
        if m:
            out["po_number"] = m.group(1).strip()

    # Shipping address: line(s) after "Shipping", "Delivery", "Ship to"
    for label in ["shipping", "ship to", "delivery address", "delivery", "consignee"]:
        m = re.search(rf"{re.escape(label)}[\.\s:\-]*\n(.*?)(?=\n\s*(?:Phone|GSTIN|Amount|Note|Date|Total|Discount|Item))", text, re.I | re.DOTALL)
        if m:
            addr = m.group(1).strip()
            addr = re.sub(r"\s+", " ", addr).strip()
            addr = re.sub(r"[\[\]’]", "", addr).strip()
            if len(addr) > 5 and not re.match(r"^[\d.\s]+$", addr):
                out["shipping_address"] = addr[:200]
                break

        if not out.get("shipping_address"):
            m = re.search(rf"{re.escape(label)}\s*[:;\-\s]*([^\n]+)", text, re.I)
            if m:
                addr = m.group(1).strip()
                addr = re.sub(r"\s+", " ", addr).strip()
                addr = re.sub(r"[\[\]’]", "", addr).strip()
                # Stop at next label (e.g. Subtotal) or keep under 200 chars
                if len(addr) > 5 and not re.match(r"^[\d.\s]+$", addr):
                    out["shipping_address"] = addr[:200]
                    break
    if not out.get("shipping_address"):
        # Fallback to look for a zip/pin code pattern with lines around it
        m = re.search(r"^[A-Za-z0-9 \t,.'\-]+?\s\d{5,6}[ \t]*$", text, re.M)
        if m:
            out["shipping_address"] = m.group(0).strip()

    # Totals: Subtotal, Discount, GST, Total
    m = re.search(r"\b(?:subtotal|taxable\s*amount)\s*[:;\-\s]*([\d,]+\.?\d*)", text, re.I)
    if not m:
        # Fallback to amount just before discount if subtotal label missing
        m = re.search(r"([\d,]+\.\d{2})\]?\s*\n\s*(?:DISCOUNT|TAX|TAXABLE)", text, re.I)
    if m:
        try:
            out["subtotal"] = float(re.sub(r"[^\d.]", "", m.group(1)))
        except (ValueError, TypeError):
            pass

    m = re.search(r"\b(?:discount|less|deduction).*?([\d,]+\.\d+)", text, re.I)
    if m:
        try:
            out["discount"] = float(re.sub(r"[^\d.]", "", m.group(1)))
        except (ValueError, TypeError):
            pass

    # GST amount (sum of individual taxes if present, or total GST label)
    tax_matches = re.findall(r"\b(?:sgst|cgst|igst)[\s\w@%]*[:;\-\s\.]*(?:rs\.?|inr|₹)?\s*([\d,]+\.\d+)", text, re.I | re.M)
    if tax_matches:
        try:
            out["gst"] = sum(float(re.sub(r"[^\d.]", "", x)) for x in tax_matches)
        except:
            pass
    if not out.get("gst"):
        m = re.search(r"\bgst\s*[:;\-\s]*(?:rs\.?|inr|₹)?\s*([\d,]+\.?\d*)", text, re.I)
        if m:
            try:
                out["gst"] = float(re.sub(r"[^\d.]", "", m.group(1)))
            except (ValueError, TypeError):
                pass

    # Final total: "grand total" or "total" (not "subtotal")
    for pat in [
        r"\b(?:grand|final|payable)\s+(?:total|amount)\s*[:;\-\s\.]*(?:rs\.?|inr|₹)?\s*([\d,]+\.?\d*)",
        r"(?<!sub)\btotal\s*[:;\-\s\.]*(?:rs\.?|inr|₹)?\s*([\d,]+\.?\d*)",
        r"\bdue\s+amount\s*[:;\-\s\.]*(?:rs\.?|inr|₹)?\s*([\d,]+\.?\d*)"
    ]:
        m = re.search(pat, text, re.I)
        if m:
            try:
                out["final_total"] = float(re.sub(r"[^\d.]", "", m.group(1)))
                break
            except (ValueError, TypeError):
                pass

    return out


def _merge_rule_based(llm_data: Dict[str, Any], ocr_text: str) -> Dict[str, Any]:
    """Fill any null/empty LLM fields with rule-based extraction from OCR text."""
    rule = _extract_fields_from_text(ocr_text)
    for key in ["invoice_number", "invoice_date", "supplier_gst_number", "bill_to_gst_number",
                "po_number", "shipping_address"]:
        val = llm_data.get(key)
        if val is None or (isinstance(val, str) and (not val.strip() or val.strip().lower() in ['n/a', 'none', '-', 'null', 'not found', 'missing'])):
            if rule.get(key):
                llm_data[key] = rule[key]
                fc = llm_data.get("field_confidence") or {}
                fc[key] = 0.85
    for key in ["subtotal", "discount", "gst", "final_total"]:
        if llm_data.get(key) is None and rule.get(key) is not None:
            llm_data[key] = rule[key]
    return llm_data


def _fallback_extraction(ocr_text: str) -> Dict[str, Any]:
    """Extraction when LLM fails: use rule-based only, then add empty structure."""
    rule = _extract_fields_from_text(ocr_text)
    return {
        "invoice_number": rule.get("invoice_number"),
        "invoice_date": rule.get("invoice_date"),
        "supplier_gst_number": rule.get("supplier_gst_number"),
        "bill_to_gst_number": rule.get("bill_to_gst_number"),
        "po_number": rule.get("po_number"),
        "shipping_address": rule.get("shipping_address"),
        "seal_and_sign_present": False,
        "no_items": 0,
        "line_items": [],
        "subtotal": None,
        "discount": None,
        "gst": None,
        "final_total": None,
        "field_confidence": {
            k: 0.85 if rule.get(k) else 0.0
            for k in ["invoice_number", "invoice_date", "supplier_gst_number",
                      "bill_to_gst_number", "po_number", "shipping_address", "seal_and_sign_present"]
        },
        "line_item_confidence": [],
    }
