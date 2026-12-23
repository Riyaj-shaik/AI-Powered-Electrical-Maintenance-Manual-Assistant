# AI-Powered Electrical Maintenance Manual Assistant

An engineer-facing search assistant for finding model-specific maintenance instructions in PDF manuals, with exact page references. The project uses Groq as its hosted LLM provider; AWS Bedrock is not part of the design.

## Current progress

Phases 1–12 have implementation for PDF ingestion, OCR, chunking, local embeddings, ChromaDB, model-aware retrieval, optional Groq generation, the Python and Node APIs, React UI with PDF viewing, and MCP tools. Phase 13's synthetic evaluation set and runner are ready, but no benchmark has been run. The Python and JavaScript dependencies are installed locally; see the verification notes below for the remaining machine-specific limits.

## Python service setup (Windows)

Python 3.12 is recommended. Install Python and ensure the Python launcher or `python` command is available. Install Tesseract OCR separately from the [maintainer's Windows installer page](https://github.com/stweil/tesseract/wiki) and make `tesseract.exe` available on PATH, or pass its full path with `--tesseract-cmd` (or set `TESSERACT_CMD`). Then run from the repository root:

```powershell
py -3.12 -m venv .venv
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

The provider is in `rag-service/app/llm/groq_provider.py`. A `.env` file is not loaded automatically; set the key in the server terminal before starting Python, for example `$env:GROQ_API_KEY = "your-key"`. Check Groq's current [model pricing and availability](https://console.groq.com/docs/models) before enabling hosted generation.

## Python RAG API

Start the API from the `rag-service` directory:

```powershell
python -m uvicorn app.api.main:app --host 127.0.0.1 --port 8001
```

`GET /health` reports whether retrieval has been initialized and whether a Groq key is configured. `POST /query` accepts a question, optional equipment model, `top_k` (1 to 10), and `generate_answer` (false by default). Set `generate_answer` to true to request hosted generation; without a configured key the API returns retrieved source text without calling Groq. Interactive API docs are available at `http://127.0.0.1:8001/docs`.

Example request:

```json
{
  "question": "What should I check if the transformer overheats?",
  "equipment_model": "TX-450",
  "top_k": 5,
  "generate_answer": false
}
```

The API logs request method, path, status, and elapsed time. It does not log questions or API keys. FastAPI validates request fields and returns clear 422 errors for invalid input.

## Node API and React app

In a new PowerShell terminal from the repository root:

```powershell
cd backend
npm.cmd install
npm.cmd run dev
```

In another terminal:

```powershell
cd frontend
npm.cmd install
npm.cmd run dev
```

Open the Vite URL shown in the terminal, usually `http://localhost:5173`. The React app talks to the Node API, which proxies retrieval to the Python service. The phone layout stacks the answer and original PDF viewer. The Groq summary checkbox starts off, so hosted calls are opt-in.

The Node API exposes `POST /api/chat`, `GET /api/manuals`, `GET /api/manuals/:manualId/pages/:pageNumber`, `GET /api/manuals/:manualId/file`, and `GET /api/health`. Keep the backend bound to localhost for this development setup. Place real PDFs under `data/raw/manuals/`, configure their model metadata, and run ingestion before expecting them in the manual list or viewer.

## MCP server

The MCP server uses the official TypeScript SDK and proxies to the Node API. After starting the Node API, install and run it from its own directory:

```powershell
cd mcp-server
npm.cmd install
npm.cmd start
```

It exposes `search_manual` and `get_manual_page`. Use `mcp-server/mcp.config.example.json` as the starting configuration for an MCP client, replacing the example path with this repository's absolute path. MCP protocol output uses stdout; the server does not print debug text there.

## Synthetic retrieval evaluation

The committed 40-question test set is synthetic and does not include a real PDF. Build a test index with the local tools:

```powershell
python rag-service\app\ingestion\chunk_pages.py --input-dir data\evaluation --output data\evaluation\chunks.jsonl
python rag-service\app\embeddings\embed_chunks.py --input data\evaluation\chunks.jsonl --output data\evaluation\embedded_chunks.jsonl
python rag-service\app\vectorstore\chroma_store.py --input data\evaluation\embedded_chunks.jsonl
python scripts\evaluate_retrieval.py
```

The evaluator writes measured Recall@3, MRR, top-result source accuracy, model-filter accuracy, and retrieval latency to `data/evaluation/results.json`. `evaluation/report.md` documents the measures and currently reports that no results have been run. Use `--include-llm` only when you deliberately want 40 hosted Groq calls and have checked current account pricing. Groundedness still requires human review against the original wording.

## Local service order

1. Install Python and Tesseract, then install `rag-service/requirements.txt`.
2. Add PDFs and model metadata, then run extraction, chunking, embedding, and Chroma ingestion.
3. Start the Python API on port 8001.
4. Start the Node API on port 3001 and the React app on port 5173.
5. Start the MCP server only when an MCP client needs the tools.

The exact page viewer needs the original PDF to exist under `data/raw/manuals/`. OCR and retrieval can work with processed data even if the original PDF is later unavailable, but the viewer cannot.

## Verification commands

After installing dependencies, run the available checks:

```powershell
python -m pytest rag-service\tests -q
cd mcp-server
npm.cmd test
cd ..\frontend
npm.cmd run build
```

The retrieval evaluation is separate from unit tests and only produces real scores after the synthetic pages have been embedded and indexed.

## Verification on the current machine

- Python suite: 12 passed.
- MCP tests: 2 passed.
- Vite production build: passed.
- Node-to-Python smoke check: health passed, empty manual catalog returned, a model-free question requested clarification, and blank input returned HTTP 400.
- Synthetic page chunking: 40 page records produced 40 chunks.
- Not verified: actual OCR, sentence-transformer inference, vector retrieval, PDF viewing, or benchmark scores. Tesseract is not installed. Windows Application Control blocked a scikit-learn native DLL used by sentence-transformers, so no embeddings or Chroma benchmark index were generated. No Groq calls were made.

## Current machine setup status

At the Phase 1 inspection, Node.js v26.15.1 and npm 11.21.3 were available; Python and Tesseract were not discoverable by the sandbox. Python 3.12 and project dependencies were later made available in the local `.venv`. Tesseract and the embedding runtime remain blocked as described above.
