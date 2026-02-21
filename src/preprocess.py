"""
Image preprocessing for better OCR on scanned invoices.
Denoising, binarization, and deskewing.
Uses OpenCV if available; otherwise falls back to grayscale only.
"""
import numpy as np
from PIL import Image

try:
    import cv2
except ImportError:
    cv2 = None


def denoise(img: np.ndarray) -> np.ndarray:
    """Reduce noise while preserving edges (helps OCR)."""
    if cv2 is None:
        return img
    return cv2.fastNlMeansDenoising(img, None, h=10, templateWindowSize=7, searchWindowSize=21)


def binarize_adaptive(img: np.ndarray) -> np.ndarray:
    """Adaptive thresholding for varying lighting in scans."""
    if cv2 is None:
        return img
    if len(img.shape) == 3:
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    else:
        gray = img.copy()
    return cv2.adaptiveThreshold(
        gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 11, 2
    )



def preprocess_for_ocr(pil_image: Image.Image, use_denoise: bool = True) -> np.ndarray:
    """
    Full preprocessing pipeline: grayscale -> optional denoise -> adaptive binarization.
    Returns numpy array (BGR or gray) suitable for Tesseract.
    If OpenCV is not installed, returns grayscale numpy array only.
    """
    img = np.array(pil_image)
    if cv2 is None:
        if len(img.shape) == 3:
            gray = np.dot(img[..., :3], [0.2989, 0.5870, 0.1140]).astype(np.uint8)
        else:
            gray = img.copy()
        return gray
    if len(img.shape) == 3:
        gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
    else:
        gray = img.copy()

    if use_denoise:
        gray = denoise(gray)

    # Prefer adaptive threshold for invoices with shadows/quality variation
    binary = binarize_adaptive(gray)
    return binary
