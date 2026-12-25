# Laiyer

Laiyer is a legal-information chat assistant. Ask a question about a statute and it answers in plain English, citing the code sections it drew on. It gives general legal information only, never legal advice, and says so in every answer.

## How it works

1. **Ingest.** Scripts pull statute text from public sources (for example California codes from leginfo.legislature.ca.gov and the U.S. Code from Cornell LII), or from text, URLs and PDFs (`scripts/`, `utils/scrape.py`).
2. **Chunk and embed.** Text is split into chunks (`utils/chunk.py`) and embedded with OpenAI embeddings.
3. **Store.** Embeddings live in a disk-backed ChromaDB collection.
4. **Retrieve and answer.** For each question the API retrieves the closest sections and asks the model to answer only from those excerpts, with citations such as "PEN § 484" (`app/prompting.py`, `app/routes_ask.py`).
5. **Guardrails.** The system prompt refuses requests for advice, asks for jurisdiction when unsure, and ends every answer with a disclaimer. Ingestion endpoints are off by default and need an admin token when enabled.

## Stack

Python 3.11, FastAPI, OpenAI API (chat and embeddings), ChromaDB, BeautifulSoup, pypdf. The API is set up to deploy on Render (`render.yaml`) and the static chat UI on Vercel (`static/`, `vercel.json`).

## API

| Method | Path | Purpose |
|---|---|---|
| POST | `/ask` | Ask a question; returns an answer with citations |
| POST | `/search` | Semantic search over stored sections |
| POST | `/query` | Retrieval plus answer |
| POST | `/ingest/text`, `/ingest/url`, `/ingest/file` | Add sources (admin only, disabled by default) |

## Run locally

```bash
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export OPENAI_API_KEY=...          # your own key; never commit it
uvicorn main:app --reload
```

Then open `static/index.html`, or call `POST /ask` directly. A small sample statute file is in `data/sample_law.txt`.

## Disclaimer

Laiyer provides general legal information, not legal advice.
