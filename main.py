#!/usr/bin/env python3
"""
Invoice Data Extraction & Verification from Scanned PDFs.

Input:  Scanned invoice PDFs in current_directory/input/
Output: current_directory/output/<pdf_stem>/
        - extracted_data.json
        - extracted_data.xlsx
        - verifiability_report.json
        - seal_and_signature/<stem>_seal_signature.png

Requires: Ollama running locally (e.g. ollama run llama3.2), Tesseract OCR installed.
"""
import sys
from pathlib import Path

# Add project root so "from src ..." works when run from project root
ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config import INPUT_DIR, OUTPUT_DIR, ensure_dirs
from src.pipeline import run_pipeline


def main():
    ensure_dirs()
    print("Invoice OCR — Scanned PDF extraction & verification")
    print(f"Input directory:  {INPUT_DIR.absolute()}")
    print(f"Output directory: {OUTPUT_DIR.absolute()}")

    all_files = list(INPUT_DIR.glob("*.pdf")) + list(INPUT_DIR.glob("*.jpg")) + list(INPUT_DIR.glob("*.jpeg"))
    seen, files = set(), []
    for f in sorted(all_files, key=lambda x: x.name.lower()):
        if f.stem.lower() not in seen:
            seen.add(f.stem.lower())
            files.append(f)
    if not files:
        print("\nNo PDF or JPG files found in the input folder.")
        print("Please add one or more scanned invoice PDF(s) or JPG(s) to:")
        print(f"  {INPUT_DIR.absolute()}")
        print("Then run this script again.")
        return 1

    print(f"\nFound {len(files)} file(s):")
    for p in files:
        print(f"  - {p.name}")

    model = "llama3.2"  # Change if you use another Ollama model
    print(f"\nUsing Ollama model: {model}")
    print("Processing...")

    try:
        results = run_pipeline(input_dir=INPUT_DIR, output_base=OUTPUT_DIR, ollama_model=model)
    except Exception as e:
        import traceback
        print(f"Error: {e}")
        traceback.print_exc()
        return 1

    for r in results:
        out_dir = r.get("output_dir", "")
        print(f"\nDone: {r.get('doc_path', r.get('pdf_path', ''))}")
        print(f"  Output folder: {out_dir}")
        print(f"  Seal/signature saved: {r.get('seal_saved', False)}")
        summary = (r.get("report") or {}).get("summary", {})
        print(f"  Totals verified: {summary.get('totals_verified', False)}")
        if summary.get("issues"):
            print("  Issues:", summary["issues"])

    print("\nFinished.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
