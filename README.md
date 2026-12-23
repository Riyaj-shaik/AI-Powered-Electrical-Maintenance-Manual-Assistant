# AI-Powered Electrical Maintenance Manual Assistant

An engineer-facing search assistant for finding model-specific maintenance instructions in PDF manuals, with exact page references. The project uses Groq as its hosted LLM provider; AWS Bedrock is not part of the design.

## Current progress

Phase 1 established the project layout. Phases 2–6 added PDF extraction, OCR, chunking, local embeddings, ChromaDB storage, and model-aware retrieval. Phase 7 adds optional Groq answer generation. No evaluation results or performance claims are reported until measurements have been run.

## Python service setup (Windows)

Python 3.11 or newer is recommended. Install Python and ensure the Python launcher or `python` command is available. Install Tesseract OCR separately and make `tesseract.exe` available on PATH, or pass its full path with `--tesseract-cmd` (or set `TESSERACT_CMD`). Then run from the repository root:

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

The script writes one JSON Lines file per PDF to `data/processed/`. Each record retains the one-based PDF page number, original filename, file SHA-256, and configured model metadata. Pages without enough selectable text are rendered at 250 DPI and sent to Tesseract. Output records identify `text` or `ocr` and include an average OCR word confidence when Tesseract supplies one. If OCR returns no text, the page remains marked `needs_ocr`. Override locations with `--manuals-dir`, `--output-dir`, and `--metadata-file`; tune rendering with `--ocr-dpi` (100 to 600).

Run the ingestion unit tests after installing dependencies:

```powershell
python -m pytest rag-service\tests -q
```

## Chunking and local embeddings

Chunk extracted pages without merging text across page boundaries:

```powershell
python rag-service\app\ingestion\chunk_pages.py
```

This reads `*.pages.jsonl` from `data/processed/` and writes `chunks.jsonl`. The default chunk size is 1,000 characters with 150 characters of overlap. Section headings are retained when recognizable; every chunk keeps its manual, model, page, text/OCR source, and OCR confidence metadata.

Generate CPU embeddings locally:

```powershell
python rag-service\app\embeddings\embed_chunks.py
```

The default model is `sentence-transformers/all-MiniLM-L6-v2`. Its model files are downloaded the first time it runs, so that first run needs internet access; inference then runs locally on CPU and does not call a paid API. The script writes vectors and their source metadata to `data/processed/embedded_chunks.jsonl` for the vector-store phase. Change the model with `--model` and batch size with `--batch-size`.

## Local vector store

Store the embedded chunks in ChromaDB:

```powershell
python rag-service\app\vectorstore\chroma_store.py
```

ChromaDB persists under `rag-service/chroma_db/` and stores the chunk text, vector, and citation metadata. Ingestion uses each stable `chunk_id` with upsert, so processing the same embedded file again updates those chunks instead of duplicating them. Search requires an exact equipment model filter and accepts a query embedding from the retrieval layer.

## Model-aware retrieval

The retrieval layer embeds each question with the same local sentence-transformer model and searches Chroma with an exact equipment-model filter. Missing or conflicting model information returns a clarification status without searching. Results include the matching text, manual name, model, page, section, OCR information, and Chroma distance. The default distance cutoff is `0.9` and can be changed when constructing `ManualRetriever`; it must be tuned with the evaluation set before relying on it operationally.

The retrieval module is `rag-service/app/rag/retriever.py`. It is ready to be called by the Python API in a later phase; no HTTP service is added here.

## Optional Groq answer generation

Local extraction, embeddings, Chroma storage, and retrieval do not need a Groq key. To request generated answers, set `GROQ_API_KEY` in the server environment; keep it out of source control and the frontend. `GROQ_MODEL` optionally overrides the default model. Temperature, request timeout, and output token limit can be set when constructing `GroqAnswerProvider`.

Groq is a hosted API and may charge for usage based on the account and model. The provider makes no request until it has a key and receives matching retrieval evidence. It requests structured output, assigns sources only from the retrieved chunks, keeps original excerpts available to the caller, and marks every answer for engineer verification. Rate limits, timeouts, and provider failures return safe errors without logging prompts or secrets.

The provider is in `rag-service/app/llm/groq_provider.py`; the API layer will connect it in a later phase. Check Groq's current [model pricing and availability](https://console.groq.com/docs/models) before enabling hosted generation.

## Current machine setup status

At the time of Phase 1 inspection, Node.js v26.15.1 and npm 11.21.3 were available. Python and Tesseract were not found on PATH. The OCR implementation therefore has not been executed on this machine and requires those local installs before it can process manuals.
