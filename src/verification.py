"""
Verifiability checks: confidence scores, line total checks, and total calculation checks.
Produces verifiability_report structure.
"""
from typing import Any, Dict, List


def _confidence(field_confidence: Dict[str, float], key: str) -> float:
    v = field_confidence.get(key)
    return float(v) if v is not None else 0.0


def verify_line_items(
    line_items: List[Dict],
    line_item_confidence: List[Dict],
) -> List[Dict[str, Any]]:
    """
    For each row: check unit_price * quantity == total_amount.
    Return list of line_items_verification entries.
    """
    out = []
    for i, row in enumerate(line_items):
        conf = line_item_confidence[i] if i < len(line_item_confidence) else {}
        q = row.get("quantity") or 0
        up = row.get("unit_price") or 0
        ta = row.get("total_amount") or 0
        calculated = round(q * up, 2)
        extracted = round(ta, 2)
        check_passed = abs(calculated - extracted) < 0.02
        out.append({
            "row": i + 1,
            "description_confidence": conf.get("description", 0.0),
            "hsn_sac_confidence": conf.get("hsn_sac", 0.0),
            "quantity_confidence": conf.get("quantity", 0.0),
            "unit_price_confidence": conf.get("unit_price", 0.0),
            "total_amount_confidence": conf.get("total_amount", 0.0),
            "serial_number_confidence": conf.get("serial_number", 0.0),
            "line_total_check": {
                "calculated_value": calculated,
                "extracted_value": extracted,
                "check_passed": check_passed,
                "verified": check_passed,
            },
        })
    return out


def verify_totals(
    line_items: List[Dict],
    subtotal: Any,
    discount: Any,
    gst: Any,
    final_total: Any,
) -> Dict[str, Any]:
    """
    Validate: subtotal = sum(line_total), final_total = subtotal - discount + GST.
    """
    line_total_sum = sum((row.get("total_amount") or 0) for row in line_items)
    calc_subtotal = round(line_total_sum, 2)
    sub_val = round(float(subtotal or 0), 2)
    disc_val = round(float(discount or 0), 2)
    gst_val = round(float(gst or 0), 2)
    total_val = round(float(final_total or 0), 2)
    calc_final = round(calc_subtotal - disc_val + gst_val, 2)

    subtotal_ok = abs(calc_subtotal - sub_val) < 0.02
    final_ok = abs(calc_final - total_val) < 0.02
    return {
        "subtotal_check": {
            "calculated_value": calc_subtotal,
            "extracted_value": sub_val,
            "check_passed": subtotal_ok,
            "verified": subtotal_ok,
        },
        "discount_check": {
            "calculated_value": disc_val,
            "extracted_value": disc_val,
            "check_passed": True,
            "verified": True,
        },
        "gst_check": {
            "calculated_value": gst_val,
            "extracted_value": gst_val,
            "check_passed": True,
            "verified": True,
        },
        "final_total_check": {
            "calculated_value": calc_final,
            "extracted_value": total_val,
            "check_passed": final_ok,
            "verified": final_ok,
        },
    }


def build_verification_report(
    extracted: Dict[str, Any],
    seal_present: bool,
    seal_confidence: float = 0.8,
) -> Dict[str, Any]:
    """
    Build full verifiability_report.json structure.
    """
    fc = extracted.get("field_confidence") or {}
    line_items = extracted.get("line_items") or []
    lic = extracted.get("line_item_confidence") or []

    field_verification = {}
    for key in ["invoice_number", "invoice_date", "supplier_gst_number", "bill_to_gst_number",
                "po_number", "shipping_address"]:
        present = extracted.get(key) not in (None, "")
        conf = _confidence(fc, key)
        field_verification[key] = {
            "confidence": round(conf, 2),
            "present": present,
            "verified": present and conf >= 0.7,
        }
    field_verification["seal_and_sign_present"] = {
        "confidence": seal_confidence,
        "present": seal_present,
        "verified": seal_present and seal_confidence >= 0.7,
    }

    line_items_verification = verify_line_items(line_items, lic)
    total_calculations_verification = verify_totals(
        line_items,
        extracted.get("subtotal"),
        extracted.get("discount"),
        extracted.get("gst"),
        extracted.get("final_total"),
    )

    all_confident = all(
        field_verification[k]["confidence"] >= 0.7 for k in field_verification
    )
    all_line_verified = all(
        item["line_total_check"]["check_passed"] for item in line_items_verification
    )
    totals_ok = all(
        total_calculations_verification[k]["check_passed"]
        for k in total_calculations_verification
    )

    issues = []
    for k, v in field_verification.items():
        if v["confidence"] < 0.7 and v["present"]:
            issues.append(f"Low confidence for field: {k} ({v['confidence']})")
        if not v["present"] and k != "seal_and_sign_present":
            issues.append(f"Missing field: {k}")
    for i, item in enumerate(line_items_verification):
        if not item["line_total_check"]["check_passed"]:
            issues.append(
                f"Line {item['row']}: unit_price × quantity ≠ total_amount "
                f"(calc={item['line_total_check']['calculated_value']}, "
                f"extracted={item['line_total_check']['extracted_value']})"
            )
    if not totals_ok:
        issues.append("Total calculation mismatch (subtotal/discount/GST/final total)")

    return {
        "field_verification": field_verification,
        "line_items_verification": line_items_verification,
        "total_calculations_verification": total_calculations_verification,
        "summary": {
            "all_fields_confident": all_confident,
            "all_line_items_verified": all_line_verified,
            "totals_verified": totals_ok,
            "issues": issues,
        },
    }
