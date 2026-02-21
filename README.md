# Invoice Data Extraction & Verification from Scanned PDFs

Solution for reading **scanned invoice PDFs** (image-based, non-searchable), extracting structured information using **open-source OCR + Ollama LLM**, and performing **verifiability checks**. Outputs: JSON, Excel, verifiability report, and cropped seal/signature image.

---

## Approach

### 1. Pipeline Overview

1. **Input**: Scanned PDFs in `input/` (current directory).
2. **PDF → Images**: Each page is rendered to an image (PyMuPDF) at 2× resolution for better OCR.
3. **Preprocessing**: Grayscale → denoising (OpenCV `fastNlMeansDenoising`) → adaptive binarization. This improves robustness across different scan quality and lighting.
4. **OCR**: Tesseract (pytesseract) on preprocessed images; text from all pages is concatenated.
5. **Structured extraction**: The raw OCR text is sent to **Ollama** (local LLM) with a strict JSON prompt. The model returns structured fields (invoice number, date, GST numbers, PO, shipping address, seal presence, line items with description/HSN/quantity/unit price/total, subtotal/discount/GST/final total) and per-field confidence scores.
6. **Seal/signature**: The bottom 25% of the last page is cropped and saved as the seal/signature region; `seal_and_sign_present` is set to true when this image is saved (and optionally from LLM if it infers from text).
7. **Verification**:  
   - **Line items**: For each row, check `unit_price × quantity = total_amount`.  
   - **Totals**: `subtotal = sum(line totals)`, `final_total = subtotal - discount + GST`.  
   - **Confidence**: Each field and line-item field gets a 0–1 confidence; summary flags and an `issues` list highlight failed checks or low confidence for manual review.
8. **Output**:  
   - `output/extracted_data.json`  
   - `output/extracted_data.xlsx`  
   - `output/verifiability_report.json`  
   - `output/seal_and_signature/<stem>_seal_signature.png`  

(If multiple PDFs are in `input/`, each gets its own subfolder under `output/<pdf_stem>/`.)

### 2. Models & Components

| Component        | Choice              | Role |
|-----------------|---------------------|------|
| PDF → images    | **PyMuPDF** (fitz)  | No external Poppler; works on Windows. |
| Preprocessing   | **OpenCV**          | Denoising, adaptive binarization. |
| OCR             | **Tesseract**       | Open-source, no fine-tuning; English. |
| LLM             | **Ollama** (e.g. llama3.2) | Structured extraction and confidence from OCR text. |

- **No fine-tuning**: Tesseract and Ollama are used as-is. Generalisation comes from preprocessing, prompt design, and verification logic.
- **Ollama**: Run locally (`ollama run llama3.2` or similar). The prompt instructs the model to return a single JSON object with the required fields and nested `field_confidence` / `line_item_confidence`.

### 3. Preprocessing

- **Denoising**: `cv2.fastNlMeansDenoising` to reduce noise while keeping edges.
- **Binarization**: `cv2.adaptiveThreshold` (Gaussian) so varying brightness across the scan is handled.
- Applied per page before OCR; improves accuracy on low-quality or noisy scans.

### 4. Verifiability

- **Confidence**: 0–1 per field and per line-item field from the LLM; seal presence gets a fixed 0.8 when a crop is saved.
- **Line total check**: `unit_price × quantity` vs extracted `total_amount` (tolerance 0.02).
- **Total checks**: Subtotal = sum of line totals; final total = subtotal − discount + GST; all with same tolerance.
- **Flags**: `verified`-style outcome via `check_passed` in the report; `summary.issues` lists failed validations and low-confidence fields for manual review.

### 5. Generalisability

- Works across different invoice layouts by using LLM to interpret OCR text rather than fixed regex.
- Preprocessing helps across image quality; verification catches extraction and math errors.
- Modular design: swap OCR (e.g. PaddleOCR) or model in `extraction.py` without changing the rest.

---

## Setup

### Prerequisites

1. **Python 3.9+**
2. **Tesseract OCR**  
   - Windows: install from [GitHub - tesseract](https://github.com/UB-Mannheim/tesseract/wiki). If not on `PATH`, set env var: `TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe` (adjust path as needed).  
   - Linux: `sudo apt install tesseract-ocr`
3. **Ollama**  
   - Install from [ollama.com](https://ollama.com) and run:  
     `ollama run llama3.2`  
   (or another model; set the same name in `src/extraction.py` / `main.py` if you change it.)

### Install

```bash
cd d:\projects\Invoice_OCR
python -m venv .venv
.venv\Scripts\activate   # Windows
pip install -r requirements.txt
```

### Run (CLI)

1. Put one or more scanned invoice PDFs in the **input** folder:
   - `input/` is created automatically if missing; it is under the **current working directory** (the folder from which you run the script).
2. From the project root (so `input/` and `output/` are in the current directory):

   ```bash
   python main.py
   ```

3. If no PDFs are in `input/`, the script prints the path to `input/` and asks you to add PDFs and run again.
4. Outputs appear in `output/` (or `output/<pdf_stem>/` for multiple PDFs).

### Run (Web App)

1. Start the web server:
   ```bash
   py -m uvicorn app:app --reload --host 0.0.0.0 --port 8000
   ```
2. Open http://localhost:8000 in your browser.
3. Upload a scanned invoice PDF via drag-and-drop or file picker.
4. Click **Process Invoice** and wait (30–60 seconds).
5. View extracted data, verification report, seal/signature image, and download JSON/Excel.

---

## Project Structure

```
Invoice_OCR/
├── input/                    # Place scanned invoice PDFs here
├── output/                   # extracted_data.json, .xlsx, verifiability_report.json, seal_and_signature/
├── src/
│   ├── config.py             # Paths (input/output dirs)
│   ├── preprocess.py         # Denoising, binarization
│   ├── pdf_utils.py          # PDF → images (PyMuPDF)
│   ├── ocr.py                # Tesseract OCR
│   ├── extraction.py         # Ollama structured extraction
│   ├── seal_detection.py     # Crop and save seal/signature region
│   ├── verification.py       # Line and total checks, report
│   ├── export.py             # JSON, Excel, report export
│   └── pipeline.py           # End-to-end pipeline
├── main.py                   # CLI entry; ensures input is used
├── requirements.txt
└── README.md
```

---

## Outputs

- **extracted_data.json**: Invoice fields and line items in JSON.
- **extracted_data.xlsx**: Same data in Excel (Header sheet + Line Items sheet).
- **verifiability_report.json**: Field confidence, line-item checks, total checks, and `summary.issues` for manual review.
- **seal_and_signature/<name>_seal_signature.png**: Cropped image of the bottom part of the last page (seal/signature area).

---

## License

Open-source components only (Tesseract, PyMuPDF, OpenCV, Ollama, etc.). Use and modify as needed for your assessment and ERP workflows.
