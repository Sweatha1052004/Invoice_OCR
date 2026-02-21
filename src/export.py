"""
Export extracted data to extracted_data.json, extracted_data.xlsx,
and verifiability_report.json.
"""
import json
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd

from .config import OUTPUT_DIR


def _to_serializable(obj: Any) -> Any:
    """Convert for JSON (e.g. numpy types)."""
    if isinstance(obj, dict):
        return {k: _to_serializable(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_to_serializable(v) for v in obj]
    if hasattr(obj, "item"):
        return obj.item()
    if isinstance(obj, (float, int)):
        return obj
    return obj


def export_extracted_json(data: Dict[str, Any], output_path: Path) -> None:
    """Write extracted_data.json (without internal confidence keys if desired; here we include all)."""
    # Export structure for downstream: main fields + line_items (no raw field_confidence in main export if you want)
    export = {
        "invoice_number": data.get("invoice_number"),
        "invoice_date": data.get("invoice_date"),
        "supplier_gst_number": data.get("supplier_gst_number"),
        "bill_to_gst_number": data.get("bill_to_gst_number"),
        "po_number": data.get("po_number"),
        "shipping_address": data.get("shipping_address"),
        "seal_and_sign_present": data.get("seal_and_sign_present"),
        "no_items": data.get("no_items"),
        "line_items": data.get("line_items", []),
        "subtotal": data.get("subtotal"),
        "discount": data.get("discount"),
        "gst": data.get("gst"),
        "final_total": data.get("final_total"),
    }
    export = _to_serializable(export)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(export, f, indent=2, ensure_ascii=False)


def export_extracted_xlsx(data: Dict[str, Any], output_path: Path) -> None:
    """Write extracted_data.xlsx: one sheet for header fields, one for line items."""
    header = {
        "Field": [
            "invoice_number", "invoice_date", "supplier_gst_number", "bill_to_gst_number",
            "po_number", "shipping_address", "seal_and_sign_present", "no_items",
            "subtotal", "discount", "gst", "final_total",
        ],
        "Value": [
            data.get("invoice_number"),
            data.get("invoice_date"),
            data.get("supplier_gst_number"),
            data.get("bill_to_gst_number"),
            data.get("po_number"),
            data.get("shipping_address"),
            data.get("seal_and_sign_present"),
            data.get("no_items"),
            data.get("subtotal"),
            data.get("discount"),
            data.get("gst"),
            data.get("final_total"),
        ],
    }
    df_header = pd.DataFrame(header)
    line_items: List[Dict] = data.get("line_items") or []
    if line_items:
        df_lines = pd.DataFrame(line_items)
    else:
        df_lines = pd.DataFrame(columns=["description", "hsn_sac", "quantity", "unit_price", "total_amount", "serial_number"])

    with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
        df_header.to_excel(writer, sheet_name="Header", index=False)
        df_lines.to_excel(writer, sheet_name="Line Items", index=False)


def export_verifiability_report(report: Dict[str, Any], output_path: Path) -> None:
    """Write verifiability_report.json."""
    report = _to_serializable(report)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)


def write_all_outputs(
    extracted: Dict[str, Any],
    verifiability_report: Dict[str, Any],
    output_dir: Path,
) -> None:
    """Write extracted_data.json, extracted_data.xlsx, verifiability_report.json to output_dir."""
    export_extracted_json(extracted, output_dir / "extracted_data.json")
    export_extracted_xlsx(extracted, output_dir / "extracted_data.xlsx")
    export_verifiability_report(verifiability_report, output_dir / "verifiability_report.json")
