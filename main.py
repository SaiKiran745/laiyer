import os
import uuid
from typing import Optional, Dict, Any, List, Tuple

import httpx
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel
from bs4 import BeautifulSoup

# ---------------------------
# Config
# ---------------------------
# Accept any *.vercel.app (previews), plus localhost.
# You can further restrict later by setting FRONTEND_ORIGIN_REGEX.
FRONTEND_ORIGIN_REGEX = os.environ.get(
    "FRONTEND_ORIGIN_REGEX",
    r"^https?://([a-z0-9-]+\.)*vercel\.app$"
)

ADMIN_TOKEN = os.environ.get("ADMIN_TOKEN")  # required for admin routes
ENABLE_INGEST = os.environ.get("ENABLE_INGEST", "false").lower() == "true"
CHROMA_PATH = os.environ.get("CHROMA_PATH", "./chroma_db")

DISCLAIMER = (
    "Disclaimer: I’m an AI providing general legal information, not legal advice. "
    "For advice about your specific situation, consult a licensed attorney."
)

# ---------------------------
# FastAPI app + CORS
# ---------------------------
app = FastAPI(title="Laiyer API")

app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=FRONTEND_ORIGIN_REGEX,   # allow *.vercel.app previews
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Optional: local dev convenience (uncomment if needed)
# app.add_middleware(
#     CORSMiddleware,
#     allow_origins=["http://localhost:3000","http://127.0.0.1:3000","http://localhost:5173","http://127.0.0.1:5173"],
#     allow_credentials=False,
#     allow_methods=["*"],
#     allow_headers=["*"],
# )

# Small helper: respond OK to stray preflights (not strictly required because CORSMiddleware handles it)
@app.options("/{rest_of_path:path}")
def preflight_catchall(rest_of_path: str = ""):
    return Response(status_code=204)

# ---------------------------
# OpenAI (embeddings + answer)
# ---------------------------
from openai import OpenAI
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY")
if not OPENAI_API_KEY:
    raise RuntimeError("Missing OPENAI_API_KEY")
openai_client = OpenAI(api_key=OPENAI_API_KEY)

EMBED_MODEL = os.environ.get("OPENAI_EMBED_MODEL", "text-embedding-3-small")
CHAT_MODEL = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")

def embed_text(text: str) -> List[float]:
    text = text.replace("\n", " ")
    resp = openai_client.embeddings.create(model=EMBED_MODEL, input=text)
    return resp.data[0].embedding

# ---------------------------
# ChromaDB (0.5.x)
# ---------------------------
import chromadb
client = chromadb.PersistentClient(path=CHROMA_PATH)
collection = client.get_or_create_collection(name="laws", metadata={"hnsw:space": "cosine"})

# ---------------------------
# Schemas
# ---------------------------
class IngestTextPayload(BaseModel):
    id: Optional[str] = None
    text: str
    metadata: Optional[Dict[str, Any]] = None
    title: Optional[str] = None
    url: Optional[str] = None
    source_id: Optional[str] = "ad-hoc"

class IngestUrlPayload(BaseModel):
    url: str
    title: Optional[str] = None
    source_id: Optional[str] = None

class SearchPayload(BaseModel):
    q: str
    top_k: int = 5

class QueryPayload(BaseModel):
    question: str
    top_k: int = 3

class DeletePayload(BaseModel):
    source_id: str

# ---------------------------
# Helpers
# ---------------------------
def scrape_clean(url: str) -> Tuple[str, str]:
    with httpx.Client(timeout=30) as s:
        r = s.get(url, follow_redirects=True)
        r.raise_for_status()
        html = r.text
    soup = BeautifulSoup(html, "lxml")
    title = soup.title.text.strip() if soup.title else url
    for bad in soup(["script", "style", "noscript"]):
        bad.decompose()
    text = " ".join(soup.get_text(" ").split())
    return title, text

def chunk_text(text: str, max_chars: int = 6000) -> List[str]:
    chunks: List[str] = []
    start = 0
    n = len(text)
    while start < n:
        end = min(start + max_chars, n)
        chunks.append(text[start:end])
        start = end
    return chunks or [""]

def require_admin(x_admin_token: Optional[str]) -> None:
    if not ADMIN_TOKEN:
        raise HTTPException(status_code=500, detail="ADMIN_TOKEN not set on server")
    if x_admin_token != ADMIN_TOKEN:
        raise HTTPException(status_code=401, detail="Unauthorized: invalid admin token")

def require_ingest_enabled() -> None:
    if not ENABLE_INGEST:
        raise HTTPException(status_code=404, detail="Not found")

def make_citation(md: Dict[str, Any]) -> str:
    title = (md or {}).get("title") or ""
    url = (md or {}).get("url")
    if not title:
        return ""
    short = title.split("|")[0].strip()
    return f"{short} — {url}" if url else short

def log_query(question: str, answer_len: int, hits: int) -> None:
    try:
        os.makedirs("./logs", exist_ok=True)
        with open("./logs/queries.log", "a", encoding="utf-8") as f:
            f.write(f"{uuid.uuid4()}|{question.strip()}|ans={answer_len}|hits={hits}\n")
    except Exception:
        pass

# ---------------------------
# Routes
# ---------------------------
@app.get("/")
def root():
    return {"status": "ok"}

@app.get("/debug/list")
def debug_list(x_admin_token: Optional[str] = Header(None)):
    require_ingest_enabled()
    require_admin(x_admin_token)
    docs = collection.get(include=["metadatas"], limit=10000)
    counts: Dict[str, int] = {}
    titles: Dict[str, str] = {}
    urls: Dict[str, str] = {}
    if docs and docs.get("ids"):
        for md in docs["metadatas"]:
            md = md or {}
            sid = md.get("source_id") or "unknown"
            counts[sid] = counts.get(sid, 0) + 1
            if "title" in md:
                titles[sid] = md.get("title")
            if "url" in md:
                urls[sid] = md.get("url")
    out = []
    for sid, cnt in sorted(counts.items(), key=lambda x: -x[1]):
        out.append({
            "source_id": sid,
            "count": cnt,
            "title": titles.get(sid),
            "url": urls.get(sid),
        })
    return {"sources": out}

@app.post("/ingest/text")
def ingest_text(p: IngestTextPayload, x_admin_token: Optional[str] = Header(None)):
    require_ingest_enabled()
    require_admin(x_admin_token)
    doc_id = p.id or str(uuid.uuid4())
    emb = embed_text(p.text)
    metadata = {
        "source_id": p.source_id or "ad-hoc",
        "title": p.title,
        "url": p.url,
        **(p.metadata or {}),
    }
    collection.add(ids=[doc_id], documents=[p.text], metadatas=[metadata], embeddings=[emb])
    return {"status": "ok", "id": doc_id}

@app.post("/ingest/url")
def ingest_url(p: IngestUrlPayload, x_admin_token: Optional[str] = Header(None)):
    require_ingest_enabled()
    require_admin(x_admin_token)
    title, text = scrape_clean(p.url)
    chunks = chunk_text(text)
    ids = [str(uuid.uuid4()) for _ in chunks]
    embs = [embed_text(c) for c in chunks]
    metadata = [{
        "source_id": p.source_id or p.url,
        "title": p.title or title,
        "url": p.url,
        "chunk_index": i,
    } for i in range(len(chunks))]
    collection.add(ids=ids, documents=chunks, metadatas=metadata, embeddings=embs)
    return {"status": "ok", "source_id": p.source_id or p.url, "title": p.title or title, "added": len(chunks)}

@app.post("/ingest/file")
def ingest_file(file: UploadFile = File(...), title: Optional[str] = Form(None), x_admin_token: Optional[str] = Header(None)):
    require_ingest_enabled()
    require_admin(x_admin_token)
    try:
        content_bytes = file.file.read()
        content = content_bytes.decode("utf-8", errors="ignore")
    except Exception:
        raise HTTPException(status_code=400, detail="Only utf-8 text files supported in this endpoint.")
    chunks = chunk_text(content)
    ids = [str(uuid.uuid4()) for _ in chunks]
    embs = [embed_text(c) for c in chunks]
    metadatas = [{
        "source_id": f"upload:{file.filename}",
        "title": title or file.filename,
        "url": None,
        "chunk_index": i,
    } for i in range(len(chunks))]
    collection.add(ids=ids, documents=chunks, metadatas=metadatas, embeddings=embs)
    return {"status": "ok", "source_id": f"upload:{file.filename}", "added": len(chunks)}

@app.post("/search")
def search(p: SearchPayload):
    q_emb = embed_text(p.q)
    want = max(1, min(p.top_k, 20))
    res = collection.query(query_embeddings=[q_emb], n_results=want, include=["documents", "metadatas", "distances"])
    matches = []
    if res and res.get("documents"):
        docs = res["documents"][0]
        metas = res["metadatas"][0]
        dists = res["distances"][0]
        for doc, md, dist in zip(docs, metas, dists):
            matches.append({
                "title": (md or {}).get("title"),
                "url": (md or {}).get("url"),
                "source_id": (md or {}).get("source_id"),
                "snippet": (doc[:400] + "…") if doc and len(doc) > 400 else doc,
                "distance": float(dist),
            })
    return {"matches": matches}

@app.post("/query")
def query_answer(p: QueryPayload):
    q_emb = embed_text(p.question)
    want = max(1, min(p.top_k, 8))
    res = collection.query(query_embeddings=[q_emb], n_results=want, include=["documents", "metadatas"])
    docs = res.get("documents", [[]])[0] if res else []
    metas = res.get("metadatas", [[]])[0] if res else []

    if not docs:
        log_query(p.question, 0, 0)
        return {"answer": f"I couldn't find any relevant passages yet.\n\n{DISCLAIMER}", "sources": []}

    citations = [make_citation(md) for md in metas]
    citations = [c for c in citations if c]
    cite_block = "\n".join(f"- {c}" for c in citations[:5]) if citations else ""

    context = "\n\n".join(d[:1500] for d in docs if d)[:4000]
    prompt = (
        "You are a legal information assistant. Answer ONLY from the provided passages. "
        "Summarize clearly, and include the key citation(s) by section/name in your prose. "
        "If the answer isn't present, say you don't know.\n\n"
        f"PASSAGES:\n{context}\n\n"
        f"USER QUESTION: {p.question}\n\n"
        "ANSWER:"
    )
    comp = openai_client.chat.completions.create(
        model=CHAT_MODEL,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.2,
    )
    answer_core = comp.choices[0].message.content.strip()
    final_answer = answer_core
    if cite_block:
        final_answer += f"\n\nSources:\n{cite_block}"
    final_answer += f"\n\n{DISCLAIMER}"

    log_query(p.question, len(final_answer), len(docs))

    sources = []
    for md in metas:
        sources.append({
            "source_id": (md or {}).get("source_id"),
            "title": (md or {}).get("title"),
            "url": (md or {}).get("url"),
            "snippets": []
        })
    return {"answer": final_answer, "sources": sources}

@app.post("/delete")
def delete_source(p: DeletePayload, x_admin_token: Optional[str] = Header(None)):
    require_ingest_enabled()
    require_admin(x_admin_token)
    collection.delete(where={"source_id": p.source_id})
    return {"status": "ok", "deleted": p.source_id}
