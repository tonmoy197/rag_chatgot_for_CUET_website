## CUET Website RAG Chatbot (local-first)

Local-first chatbot that ingests CUET website content (HTML + PDFs, with OCR fallback), keeps version history so old facts can be superseded, and answers questions with citations.

### Requirements
- Python 3.11+ recommended
- An OpenAI API key
- For OCR (optional): `tesseract-ocr` installed on your OS

### Quickstart
1) Create venv and install deps:

```bash
python -m venv .venv
```
```bash
source .venv/bin/activate
```
```bash
pip install -r requirements.txt
```

2) Configure environment:

```bash
cp .env.example .env
# edit .env to add OPENAI_API_KEY
```

3) Initialize database:

```bash
python3 -m cuetbot db init
```

4) Run local web app:

```bash
python3 -m cuetbot serve
```

Then open `http://127.0.0.1:8000`.

### CLI overview
- `python3 -m cuetbot db init`: create/update SQLite schema
- `python3 -m cuetbot ingest run --seed https://cuet.ac.bd/ --max-pages 200`: crawl + store raw + versions
- `python3 -m cuetbot embed run`: parse + chunk + embed + index
- `python3 -m cuetbot serve`: run API + UI
