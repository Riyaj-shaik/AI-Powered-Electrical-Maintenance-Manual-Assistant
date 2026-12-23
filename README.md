# AI-Powered Electrical Maintenance Manual Assistant

An engineer-facing search assistant for finding model-specific maintenance instructions in PDF manuals, with exact page references. The project uses Groq as its hosted LLM provider; AWS Bedrock is not part of the design.

## Current progress

Phase 1 established the project layout. Phase 2 adds a searchable-PDF text extraction foundation. Scanned pages are flagged for OCR in Phase 3. No evaluation results or performance claims are reported until measurements have been run.

## Python service setup (Windows)

Python 3.11 or newer is recommended. Install Python and ensure the Python launcher or `python` command is available, then run from the repository root:

```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r rag-service\requirements.txt
```

If PowerShell blocks activation, invoke the environment directly instead:

```powershell
.venv\Scripts\python.exe -m pip install -r rag-service\requirements.txt
```

Put PDF manuals in `data/raw/manuals/`. Optional metadata can be configured in `data/manual_metadata.json`, keyed by exact PDF filename. See `data/manual_metadata.example.json`. The extraction script does not infer equipment models from filenames.

Run page-level extraction from the repository root:

```powershell
python rag-service\app\ingestion\extract_pdfs.py
```

The script writes one JSON Lines file per PDF to `data/processed/`. Each record retains the one-based PDF page number, original filename, file SHA-256, and configured model metadata. Pages without enough selectable text are marked `needs_ocr`; OCR is added in Phase 3. Override the input/output locations with `--manuals-dir`, `--output-dir`, and `--metadata-file`.

## Current machine setup status

At the time of Phase 1 inspection, Node.js v26.15.1 and npm 11.21.3 were available. Python and Tesseract were not found on PATH, so the Python extractor has not yet been executed on this machine.
