import os, uuid, logging
from typing import Optional, Dict, Any, List

import httpx
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Header
from pydantic import BaseModel
from bs4 import BeautifulSoup
from fastapi.middleware.cors import CORSMiddleware
from openai import OpenAI

# ----- App -----
app = FastAPI()

# Mount /ask router
try:
    from app.routes_ask import router as ask_router
    app.include_router(ask_router)
except Exception as e:
    # Do not crash startup; show why /ask might be missing
    print(f"[boot] warn: failed to load /ask router: {type(e).__name__}: {e}")

# ----- Config -----
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY")
if not OPENAI_API_KEY:
    raise RuntimeError("Missing OPENAI_API_KEY")
openai_client = OpenAI(api_key=OPENAI_API_KEY)

EMBED_MODEL = os.environ.get("OPENAI_EMBED_MODEL", "text-embedding-3-small")
CHAT_MODEL  = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")

ENABLE_INGEST = os.environ.get("ENABLE_INGEST", "false").lower() == "true"
ADMIN_TOKEN_ENV = os.environ.get("ADMIN_TOKEN")  # required if ingestion enabled

# Optional query logging (anonymous)
LOG_QUERIES = os.environ.get("LOG_QUERIES", "true").lower() == "true"
LOG_FILE = os.environ.get("QUERY_LOG_FILE", "queries.log")
if LOG_QUERIES:
    logging.basicConfig(
        level=logging.INFO,
        format="%(message)s",
        handlers=[logging.FileHandler(LOG_FILE), logging.StreamHandler()],
    )

# ----- CORS -----
ALLOWED_ORIGINS = [
    "*",
    "https://laiyer.vercel.app",
    "http://localhost:3000", "http://127.0.0.1:3000",
    "http://localhost:5173", "http://127.0.0.1:5173",
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ----- Chroma -----
import chromadb

# IMPORTANT for Render: point to a writable path
CHROMA_PATH = os.environ.get("CHROMA_PATH", "./chroma_db")
client = chromadb.PersistentClient(path=CHROMA_PATH)
collection = client.get_or_create_collection(name="laws", metadata={"hnsw:space": "cosine"})

# ----- Schemas -----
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

# ----- Helpers -----
def embed_text(text: str) -> List[float]:
    text = text.replace("\n", " ")
    resp = openai_client.embeddings.create(model=EMBED_MODEL, input=text)
    return resp.data[0].embedding

def admin_required(x_admin_token: Optional[str] = Header(None)):
    if not ENABLE_INGEST:
        raise HTTPException(status_code=403, detail="Ingestion disabled")
    if not ADMIN_TOKEN_ENV or x_admin_token != ADMIN_TOKEN_ENV:
        raise HTTPException(status_code=401, detail="Unauthorized (admin token required)")

def scrape_clean(url: str) -> tuple[str, str]:
    with httpx.Client(timeout=45) as s:
        r = s.get(url, follow_redirects=True)
        r.raise_for_status()
        html = r.text
    soup = BeautifulSoup(html, "lxml")
    title = (soup.title.text.strip() if soup.title else url)
    for bad in soup(["script", "style", "noscript"]):
        bad.decompose()
    text = " ".join(soup.get_text(" ").split())
    return title, text

def chunk_text(text: str, max_chars: int = 6000) -> List[str]:
    chunks, i, n = [], 0, len(text)
    while i < n:
        j = min(i + max_chars, n)
        chunks.append(text[i:j])
        i = j
    return chunks or [""]

# ----- Routes -----
@app.get("/")
def root():
    return {"status": "ok"}

@app.get("/debug/info")
def debug_info():
    # quick sanity endpoint for prod
    count = 0
    try:
        got = collection.get(limit=1)
        ids = (got or {}).get("ids") or []
        count = len(ids)
    except Exception:
        pass
    return {
        "ENABLE_INGEST": ENABLE_INGEST,
        "CHROMA_PATH": CHROMA_PATH,
        "collection": "laws",
        "doc_count": count,
    }

@app.get("/debug/list")
def debug_list(x_admin_token: Optional[str] = Header(None)):
    if ENABLE_INGEST:
        if not ADMIN_TOKEN_ENV or x_admin_token != ADMIN_TOKEN_ENV:
            raise HTTPException(status_code=401, detail="Unauthorized")
    docs = collection.get(include=["metadatas"], limit=10000)
    counts: Dict[str, int] = {}
    titles: Dict[str, str] = {}
    urls: Dict[str, str] = {}
    if docs and docs.get("ids"):
        for md in docs["metadatas"]:
            sid = (md or {}).get("source_id") or "unknown"
            counts[sid] = counts.get(sid, 0) + 1
            if "title" in (md or {}):
                titles[sid] = md.get("title")
            if "url" in (md or {}):
                urls[sid] = md.get("url")
    out = []
    for sid, cnt in sorted(counts.items(), key=lambda x: -x[1]):
        out.append({"source_id": sid, "count": cnt, "title": titles.get(sid), "url": urls.get(sid)})
    return {"sources": out}

@app.post("/ingest/text")
def ingest_text(p: IngestTextPayload, x_admin_token: Optional[str] = Header(None)):
    admin_required(x_admin_token)
    doc_id = p.id or str(uuid.uuid4())
    emb = embed_text(p.text)
    metadata = {"source_id": p.source_id or "ad-hoc", "title": p.title, "url": p.url, **(p.metadata or {})}
    collection.add(ids=[doc_id], documents=[p.text], metadatas=[metadata], embeddings=[emb])
    return {"status": "ok", "id": doc_id}

@app.post("/ingest/url")
def ingest_url(p: IngestUrlPayload, x_admin_token: Optional[str] = Header(None)):
    admin_required(x_admin_token)
    title, text = scrape_clean(p.url)
    chunks = chunk_text(text)
    ids = [str(uuid.uuid4()) for _ in chunks]
    embs = [embed_text(c) for c in chunks]
    metadata = [{
        "source_id": p.source_id or p.url,
        "title": p.title or title,
        "url": p.url,
        "chunk_index": i
    } for i in range(len(chunks))]
    collection.add(ids=ids, documents=chunks, metadatas=metadata, embeddings=embs)
    return {"status": "ok", "source_id": p.source_id or p.url, "title": p.title or title, "added": len(chunks)}

@app.post("/ingest/file")
def ingest_file(file: UploadFile = File(...), title: Optional[str] = Form(None), x_admin_token: Optional[str] = Header(None)):
    admin_required(x_admin_token)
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
        "chunk_index": i
    } for i in range(len(chunks))]
    collection.add(ids=ids, documents=chunks, metadatas=metadatas, embeddings=embs)
    return {"status": "ok", "source_id": f"upload:{file.filename}", "added": len(chunks)}

@app.post("/search")
def search(p: SearchPayload):
    logging.info(f"[search] {p.q}")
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
    if LOG_QUERIES:
        logging.info(p.question)
    q_emb = embed_text(p.question)
    want = max(1, min(p.top_k, 8))
    res = collection.query(query_embeddings=[q_emb], n_results=want, include=["documents", "metadatas"])
    docs = res.get("documents", [[]])[0] if res else []
    if not docs:
        return {"answer": "I couldn't find relevant passages yet.\n\nDisclaimer: This is general legal information, not legal advice.", "sources": []}

    context = "\n\n".join(d[:1500] for d in docs if d)[:4000]
    prompt = (
        "You are a legal information assistant. Use ONLY the provided passages. "
        "Cite specific sections by title and URL when available. Keep it concise. "
        "Do NOT provide legal advice; only general information.\n\n"
        f"PASSAGES:\n{context}\n\n"
        f"QUESTION: {p.question}\n\n"
        "ANSWER:"
    )
    comp = openai_client.chat.completions.create(
        model=CHAT_MODEL,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.2,
    )
    answer = comp.choices[0].message.content.strip()
    answer += "\n\nDisclaimer: Laiyer provides general legal information, not legal advice."

    sources = []
    metas = res.get("metadatas", [[]])[0] if res else []
    for md in metas:
        sources.append({
            "source_id": (md or {}).get("source_id"),
            "title": (md or {}).get("title"),
            "url": (md or {}).get("url"),
            "snippets": []
        })
    return {"answer": answer, "sources": sources}

@app.post("/delete")
def delete_source(p: DeletePayload, x_admin_token: Optional[str] = Header(None)):
    admin_required(x_admin_token)
    collection.delete(where={"source_id": p.source_id})
    return {"status": "ok", "deleted": p.source_id}
