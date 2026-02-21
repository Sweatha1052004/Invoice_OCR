"""
OCR layer: extract raw text from invoice images using Tesseract.
"""
import os
from pathlib import Path
from typing import List

import pytesseract
from PIL import Image

from .preprocess import preprocess_for_ocr

# Optional: set TESSERACT_CMD env var if Tesseract is not on PATH (e.g. Windows)
if os.environ.get("TESSERACT_CMD"):
    pytesseract.pytesseract.tesseract_cmd = os.environ["TESSERACT_CMD"]


def run_ocr_on_image(pil_image: Image.Image, preprocess: bool = True) -> str:
    """
    Run Tesseract OCR on a single image.
    If preprocess=True, applies denoising and binarization first.
    """
    if preprocess:
        img = preprocess_for_ocr(pil_image)
        # Tesseract expects PIL or numpy; pass numpy
        text = pytesseract.image_to_string(img, lang="eng")
    else:
        text = pytesseract.image_to_string(pil_image, lang="eng")
    return text.strip()


def run_ocr_on_pages(images: List[Image.Image], preprocess: bool = True) -> str:
    """Concatenate OCR text from all pages with page separators."""
    parts = []
    for i, img in enumerate(images):
        page_text = run_ocr_on_image(img, preprocess=preprocess)
        if page_text:
            parts.append(f"--- Page {i + 1} ---\n{page_text}")
    return "\n\n".join(parts) if parts else ""
