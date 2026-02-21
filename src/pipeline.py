"""
Main pipeline: PDF/JPG -> images -> OCR -> Ollama extraction -> seal crop -> verification -> export.
"""
from pathlib import Path
from typing import Dict, Any, List, Optional

from . import config
from .pdf_utils import load_document_pages, pdf_to_images, pdf_to_text
from .ocr import run_ocr_on_pages
from .extraction import extract_with_ollama
from .seal_detection import extract_and_save_seal
from .verification import build_verification_report
from .export import write_all_outputs


def process_one_document(
    doc_path: Path,
    output_dir: Path,
    seal_output_subdir: str = "seal_and_signature",
    ollama_model: str = "llama3.2",
) -> Dict[str, Any]:
    """
    Process a single scanned invoice (PDF or JPG) and write outputs to output_dir.
    Returns dict with keys: extracted, report, seal_saved, seal_path.
    """
    config.ensure_dirs()
    doc_path = Path(doc_path)
    pages = load_document_pages(doc_path)
    if not pages:
        raise ValueError(f"No pages in document: {doc_path}")

    try:
        ocr_text = run_ocr_on_pages(pages, preprocess=True)
    except Exception:
        # Fallback: extract text from PDF only (when Tesseract unavailable)
        if doc_path.suffix.lower() == ".pdf":
            ocr_text = pdf_to_text(doc_path) or "(No text could be extracted)"
        else:
            ocr_text = "(No text could be extracted)"
    extracted = extract_with_ollama(ocr_text, model=ollama_model)

    seal_dir = output_dir / seal_output_subdir
    seal_dir.mkdir(parents=True, exist_ok=True)
    seal_saved, seal_path = extract_and_save_seal(pages, seal_dir, doc_path.stem)
    extracted["seal_and_sign_present"] = seal_saved or extracted.get("seal_and_sign_present", False)
    seal_conf = 0.8 if seal_saved else (extracted.get("field_confidence") or {}).get("seal_and_sign_present", 0.0)

    report = build_verification_report(extracted, seal_present=extracted["seal_and_sign_present"], seal_confidence=seal_conf)
    write_all_outputs(extracted, report, output_dir)

    return {
        "extracted": extracted,
        "report": report,
        "seal_saved": seal_saved,
        "seal_path": str(seal_path) if seal_path else None,
    }


def process_one_pdf(pdf_path: Path, output_dir: Path, **kwargs) -> Dict[str, Any]:
    """Alias for process_one_document (backward compatibility)."""
    return process_one_document(pdf_path, output_dir, **kwargs)


def run_pipeline(
    input_dir: Optional[Path] = None,
    output_base: Optional[Path] = None,
    ollama_model: str = "llama3.2",
) -> List[Dict[str, Any]]:
    """
    Find all PDFs and JPGs in input_dir, process each, and write outputs under output_base.
    - Single file: writes directly to output_base/ (extracted_data.json, etc.).
    - Multiple files: each gets output_base / <file_stem> / ...
    Returns list of result dicts per document.
    """
    input_dir = input_dir or config.INPUT_DIR
    output_base = output_base or config.OUTPUT_DIR
    config.ensure_dirs()

    # Collect PDF and JPG/JPEG files
    files = (
        sorted(input_dir.glob("*.pdf")) +
        sorted(input_dir.glob("*.jpg")) +
        sorted(input_dir.glob("*.jpeg"))
    )
    # Deduplicate (e.g. .jpg and .jpeg same base name) and sort
    seen = set()
    unique_files = []
    for f in files:
        key = f.stem.lower()
        if key not in seen:
            seen.add(key)
            unique_files.append(f)

    if not unique_files:
        return []

    results = []
    for doc_path in unique_files:
        # Single file -> output directly to output_base; multiple -> subfolder per file
        out_dir = output_base if len(unique_files) == 1 else (output_base / doc_path.stem)
        out_dir.mkdir(parents=True, exist_ok=True)
        res = process_one_document(doc_path, out_dir, config.SEAL_OUTPUT_SUBDIR, ollama_model)
        res["doc_path"] = str(doc_path)
        res["output_dir"] = str(out_dir)
        results.append(res)
    return results
