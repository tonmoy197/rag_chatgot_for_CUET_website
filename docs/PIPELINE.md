## CUETBot Pipeline (end-to-end)

This document explains the whole pipeline **step by step**, and points you to the **exact code files** that implement each block.

The pipeline is “local-first”:
- **SQLite** stores metadata + versions + chunks + embedding mappings
- **Raw files** are stored on disk (`data/raw/...`)
- **FAISS** stores the vector index on disk (`data/faiss.index`)
- **OpenAI** is used for embeddings + answer generation

---

## Big picture flow

### One-click entrypoint
Use this command to run everything (db init → crawl → embed), optionally start the server:

```bash
source .venv/bin/activate
python3 -m cuetbot run-all --seed https://cuet.ac.bd/ --max-pages 1000 --serve
```

Code:
- `cuetbot/cli.py` (CLI command `run-all`)
- `cuetbot/pipeline.py` (function `run_all`)

### Runtime request flow

```mermaid
flowchart TD
  runAll[run-all] --> dbInit[SQLite migrations]
  runAll --> crawl[Crawl website]
  crawl --> storeRaw[Store raw bytes on disk]
  crawl --> version[Insert new document_versions if changed]
  runAll --> embed[Parse + chunk + embed]
  embed --> faissSave[Save FAISS index]

  userQ[User question] --> chat[/POST /chat/]
  chat --> retrieve[Hybrid retrieval (FAISS + FTS)]
  retrieve --> llm[LLM answer using context]
  llm --> response[Answer + citations + as_of]
```

---

## Step 0 — Configuration and paths

### What it does
- Loads environment variables (OpenAI key, models, allowed hosts, data paths)
- Ensures the `data/` directory exists

### Code
- `cuetbot/config.py`
  - `Settings`: declares config values
  - `get_settings()`: loads `.env` and creates required folders
- `.env.example`: template you copy to `.env`

Key settings:
- `OPENAI_API_KEY`
- `CUETBOT_ALLOWED_HOSTS` (important: seed host must be in this list)
- `CUETBOT_SQLITE_PATH`, `CUETBOT_FAISS_INDEX_PATH`

---

## Step 1 — Database schema and migrations

### What it does
- Creates the SQLite DB file
- Applies migrations in `migrations/*.sql`
- Enables WAL + foreign keys

### Code
- `cuetbot/db/migrate.py`
  - `init_db()`: creates `schema_migrations`, applies `.sql` files
- `migrations/001_init.sql`: creates tables
- `cuetbot/db/commands.py`
  - `python3 -m cuetbot db init`
  - `python3 -m cuetbot db status`

### Why versions matter (old data can be false)
We never overwrite content. When the website changes, we create a **new row** in `document_versions`. Old versions remain for audit.

Tables (high level):
- `documents`: stable identity per URL
- `document_versions`: append-only changes over time (hash-based)
- `chunks`: text chunks per version
- `chunks_fts`: FTS5 index for keyword retrieval
- `embeddings`: maps `chunk_id -> faiss_id` (and model)
- `crawl_runs`, `crawl_events`: tracking and debugging crawls

---

## Step 2 — Crawl the website (ingestion)

### What it does
- Starts from a **seed URL**
- BFS-crawls links on HTML pages
- Enforces an **allowlist** of hosts (prevents leaving CUET domains)
- Fetches HTML/PDF bytes

### Code
- `cuetbot/ingest/crawler.py`
  - `crawl_bfs(...)`: BFS crawler loop
  - `extract_links(...)`: parses `<a href=...>` links and normalizes them
  - `canonicalize_url(...)`: removes fragments (`#...`) and normalizes scheme/host
- `cuetbot/ingest/commands.py`
  - `python3 -m cuetbot ingest run --seed ... --max-pages ...`

### Important behavior
- If your seed host is not in `CUETBOT_ALLOWED_HOSTS`, ingestion will stop early with an error.

---

## Step 3 — Store raw bytes and create versions

### What it does
For every fetched URL:
- Compute `sha256(content)`
- Save the raw bytes to a deterministic path:
  - `data/raw/<host>/<hash_prefix>/<hash>.bin`
- Insert or update the stable `documents` row
- Insert a new `document_versions` row **only if the hash changed**

### Code
- `cuetbot/ingest/storage.py`
  - `raw_path_for_url(...)`
  - `source_type_from_content_type(...)`
- `cuetbot/db/repo.py`
  - `upsert_document(...)`
  - `insert_version_if_changed(...)`
  - `sha256_bytes(...)`

This is the core “previous data can be false” mechanism:
- **Same hash** ⇒ no new version
- **Different hash** ⇒ new version, previous marked `is_superseded=1`

---

## Step 4 — Parse content (HTML/PDF/OCR)

### What it does
Transforms raw bytes into clean text.

- **HTML**: extract main article text + title
- **PDF**: extract per-page text; if a page has too little text, run OCR fallback

### Code
- `cuetbot/ingest/parsers.py`
  - `parse_html(url, html_bytes)`
    - uses `trafilatura` for main text extraction
  - `parse_pdf(pdf_bytes, ...)`
    - uses `pymupdf` (`fitz`) text extraction
    - OCR fallback with `pytesseract` + `Pillow`

Note: OCR requires the system package `tesseract-ocr`.

---

## Step 5 — Chunk text

### What it does
Breaks the parsed text into smaller pieces (“chunks”) so retrieval is accurate and embeddings are affordable.

### Code
- `cuetbot/embed/chunking.py`
  - `chunk_text(...)`: paragraph-based chunking (simple + fast)
  - `estimate_tokens(...)`: cheap token estimate for metadata

Chunks are stored in:
- `chunks`
- and duplicated into `chunks_fts` for keyword search

---

## Step 6 — Embed chunks + build FAISS

### What it does
For versions that have no embeddings yet:
- Parse raw doc into text
- Chunk it
- Call OpenAI embeddings API for new chunks (batched)
- Add vectors to FAISS index
- Save mapping `chunk_id -> faiss_id` into SQLite
- Persist FAISS to `data/faiss.index`

### Code
- `cuetbot/embed/commands.py`
  - CLI: `python3 -m cuetbot embed run`
  - `_unembedded_versions(...)`: finds versions that aren’t embedded yet
- `cuetbot/embed/openai_embed.py`
  - `embed_texts(texts)`: calls OpenAI embeddings; normalizes vectors
- `cuetbot/embed/faiss_index.py`
  - `load_or_create(...)`, `add_vectors(...)`, `save(...)`

Cost control:
- Only versions with no embedded chunks are processed (so unchanged pages won’t re-embed).

---

## Step 7 — Retrieval (vector + keyword)

### What it does
When the user asks a question:
- Embed the question (1 vector)
- Search FAISS for `top_k` nearest vectors
- Map FAISS ids → SQLite chunk ids
- Also query SQLite FTS5 for keyword matches
- Merge and de-duplicate results

### Code
- `cuetbot/rag/retriever.py`
  - `retrieve(question, top_k=8)`
- `cuetbot/db/repo.py`
  - `fts_search(...)` (sanitizes user text into safe FTS query)
  - `get_chunk_texts(...)`

Why hybrid matters:
- Vector search is good for “meaning”
- Keyword search is good for exact strings (names, office numbers, codes)

---

## Step 8 — Answer generation (grounded)

### What it does
Creates an answer **only from retrieved context**.

Output includes:
- `answer`
- `as_of` timestamp
- `sources` (URLs and optional page numbers)

### Code
- `cuetbot/rag/answer.py`
  - `build_context(rr)`: builds a context block with SOURCE/TITLE/FETCHED_AT/CONTENT
  - `generate_answer(question, rr)`: calls OpenAI chat model

Guardrail:
- If no context is retrieved, the bot responds with “couldn’t find relevant information” instead of guessing.

---

## Step 9 — API + UI

### What it does
Serves:
- `/` a simple chat UI (HTML+JS)
- `/chat` API endpoint for Q&A

### Code
- `cuetbot/api/web.py`
  - `GET /`: renders the UI page
  - `POST /chat`: runs retrieval + answer generation and returns JSON
- `cuetbot/api/server.py`
  - `run_dev_server(...)` uses `uvicorn`

Run it:

```bash
python3 -m cuetbot serve
```

---

## Troubleshooting checklist

### “Everything says not available”
That means DB/index are empty. Run:

```bash
python3 -m cuetbot ingest run --seed https://cuet.ac.bd/ --max-pages 300
python3 -m cuetbot embed run
python3 -m cuetbot db status
```

You should see `documents/versions/chunks/embeddings` > 0.

### OCR not working
Install system tesseract:
- Ubuntu/Debian: `sudo apt install tesseract-ocr`

---

## What to extend next (optional)
- Respect `robots.txt`
- Smarter freshness ranking (prefer newest `document_versions`)
- Expiry date extraction for notices (`expiry_date`) and down-ranking expired chunks
- Better HTML boilerplate removal
- Caching embedding calls more aggressively (chunk-hash → embedding cache table)

