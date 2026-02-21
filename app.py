"""
Invoice OCR Web Application.
FastAPI backend with file upload, pipeline execution, and result display.
"""
import sys
import shutil
import tempfile
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from src.config import INPUT_DIR, OUTPUT_DIR, ensure_dirs
from src.pipeline import process_one_document

app = FastAPI(title="Invoice OCR", description="Extract and verify invoice data from scanned PDFs")

# Serve static frontend
static_dir = ROOT / "static"
static_dir.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")


@app.get("/")
async def root():
    """Serve the frontend."""
    return FileResponse(static_dir / "index.html")


def _is_allowed_file(filename: str) -> bool:
    ext = Path(filename).suffix.lower()
    return ext in (".pdf", ".jpg", ".jpeg")


@app.post("/api/process")
async def process_invoice(file: UploadFile = File(...)):
    """
    Upload a PDF or JPG image, run the Invoice OCR pipeline, and return extracted data,
    verifiability report, and seal image.
    """
    if not file.filename or not _is_allowed_file(file.filename):
        raise HTTPException(status_code=400, detail="Please upload a PDF or JPG file.")

    # Save upload to temp file (preserve original name for seal/output naming)
    original_name = Path(file.filename).stem
    suffix = Path(file.filename).suffix.lower()
    if suffix == ".jpeg":
        suffix = ".jpg"
    tmp_dir = Path(tempfile.mkdtemp())
    tmp_path = tmp_dir / f"{original_name}{suffix}"
    with open(tmp_path, "wb") as f:
        shutil.copyfileobj(file.file, f)

    try:
        ensure_dirs()
        # Use a unique output subfolder per request
        run_id = uuid.uuid4().hex[:8]
        output_dir = OUTPUT_DIR / f"run_{run_id}"
        output_dir.mkdir(parents=True, exist_ok=True)

        result = process_one_document(
            tmp_path,
            output_dir,
            ollama_model="llama3.2",
        )

        extracted = result["extracted"]
        report = result["report"]
        seal_path = result.get("seal_path")

        # Seal image URL (relative path for frontend to fetch)
        seal_url = None
        if seal_path:
            rel = Path(seal_path).relative_to(OUTPUT_DIR)
            seal_url = f"/api/files/{rel.as_posix()}"

        # Excel download URL
        xlsx_path = output_dir / "extracted_data.xlsx"
        xlsx_url = f"/api/files/run_{run_id}/extracted_data.xlsx" if xlsx_path.exists() else None

        return JSONResponse({
            "success": True,
            "run_id": run_id,
            "extracted": extracted,
            "report": report,
            "seal_url": seal_url,
            "xlsx_url": xlsx_url,
            "summary": report.get("summary", {}),
        })
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


@app.get("/api/input")
async def list_input_files():
    """List PDF and JPG files in the input folder."""
    ensure_dirs()
    files = list(INPUT_DIR.glob("*.pdf")) + list(INPUT_DIR.glob("*.jpg")) + list(INPUT_DIR.glob("*.jpeg"))
    return JSONResponse({
        "path": str(INPUT_DIR.absolute()),
        "files": [{"name": f.name, "stem": f.stem} for f in sorted(files, key=lambda x: x.name.lower())],
    })


@app.get("/api/output")
async def list_output_files():
    """List output runs and their contents."""
    ensure_dirs()
    runs = []
    for d in sorted(OUTPUT_DIR.iterdir()):
        if d.is_dir():
            items = [f.name for f in d.rglob("*") if f.is_file()]
            runs.append({"name": d.name, "path": str(d.absolute()), "files": items})
    return JSONResponse({
        "path": str(OUTPUT_DIR.absolute()),
        "runs": runs,
    })


@app.get("/api/files/{path:path}")
async def serve_file(path: str):
    """Serve generated files (seal image, Excel) from output directory."""
    full_path = OUTPUT_DIR / path
    if not full_path.exists() or not str(full_path.resolve()).startswith(str(OUTPUT_DIR.resolve())):
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(full_path, filename=full_path.name)
