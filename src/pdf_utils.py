"""
Convert scanned PDF or image (JPG/JPEG) to page images.
Uses PyMuPDF for PDF; PIL for JPG/JPEG.
"""
from pathlib import Path
from typing import List

import fitz  # PyMuPDF
from PIL import Image
import io

# Supported input extensions
SUPPORTED_EXTENSIONS = (".pdf", ".jpg", ".jpeg")


def _is_pdf(path: Path) -> bool:
    return path.suffix.lower() == ".pdf"


def _is_image(path: Path) -> bool:
    return path.suffix.lower() in (".jpg", ".jpeg")


def load_document_pages(path: Path) -> List[Image.Image]:
    """
    Load document pages as PIL Images. Supports PDF and JPG/JPEG.
    Returns list of RGB images (one per page for PDF, single image for JPG).
    """
    path = Path(path)
    if _is_pdf(path):
        return pdf_to_images(path)
    if _is_image(path):
        img = Image.open(path).convert("RGB")
        return [img]
    raise ValueError(f"Unsupported format: {path.suffix}. Use .pdf, .jpg, or .jpeg")


def pdf_to_images(pdf_path: Path) -> List[Image.Image]:
    """
    Convert each page of a PDF to a PIL Image.
    Returns list of RGB images.
    """
    images: List[Image.Image] = []
    doc = fitz.open(pdf_path)
    for page_num in range(len(doc)):
        page = doc[page_num]
        # Render at 2x for better OCR (150 DPI equivalent)
        mat = fitz.Matrix(2.0, 2.0)
        pix = page.get_pixmap(matrix=mat, alpha=False)
        img = Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB")
        images.append(img)
    doc.close()
    return images


def pdf_to_text(pdf_path: Path) -> str:
    """
    Extract text from PDF if it has a text layer (e.g. digital PDFs).
    Use as fallback when Tesseract is not available; for scanned PDFs OCR is still preferred.
    """
    parts = []
    doc = fitz.open(pdf_path)
    for i, page in enumerate(doc):
        t = page.get_text().strip()
        if t:
            parts.append(f"--- Page {i + 1} ---\n{t}")
    doc.close()
    return "\n\n".join(parts) if parts else ""
