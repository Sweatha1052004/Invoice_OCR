"""
Configuration for Invoice OCR pipeline.
Input/Output paths: project_root/input/ and project_root/output/
(project root = directory containing main.py, so paths are consistent when run from anywhere).
"""
from pathlib import Path

# Project root = directory containing main.py (one level up from src/)
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
# Use project root so input/output are always the same regardless of cwd
BASE_DIR = _PROJECT_ROOT

# Input: scanned invoice PDFs or JPG/JPEG images
INPUT_DIR = BASE_DIR / "input"

# Output: extracted data and reports
OUTPUT_DIR = BASE_DIR / "output"

# Subfolder for seal/signature crops
SEAL_OUTPUT_SUBDIR = "seal_and_signature"

# Ensure directories exist
def ensure_dirs():
    INPUT_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUTPUT_DIR / SEAL_OUTPUT_SUBDIR).mkdir(parents=True, exist_ok=True)
