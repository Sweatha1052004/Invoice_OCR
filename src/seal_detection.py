"""
Seal and signature detection: crop bottom region of last page and save.
Optionally use Ollama vision to confirm presence (if model supports images).
"""
from pathlib import Path
from typing import Optional, Tuple

from PIL import Image


def crop_seal_region(pil_image: Image.Image, fraction: float = 0.25) -> Image.Image:
    """
    Crop bottom fraction of the image (typical seal/signature area).
    fraction: 0.25 = bottom 25% of page.
    """
    w, h = pil_image.size
    top = int(h * (1 - fraction))
    return pil_image.crop((0, top, w, h))


def save_seal_image(pil_image: Image.Image, output_path: Path) -> bool:
    """Save cropped seal/signature image; return True if saved."""
    try:
        pil_image.save(output_path)
        return True
    except Exception:
        return False


def extract_and_save_seal(
    pages: list,
    output_dir: Path,
    pdf_stem: str,
    fraction: float = 0.25,
) -> Tuple[bool, Optional[Path]]:
    """
    Crop bottom part of last page as seal/signature and save to output_dir.
    Returns (seal_saved: bool, path_or_none).
    """
    if not pages:
        return False, None
    last_page = pages[-1]
    cropped = crop_seal_region(last_page, fraction=fraction)
    name = f"{pdf_stem}_seal_signature.png"
    path = output_dir / name
    saved = save_seal_image(cropped, path)
    return saved, path if saved else None
