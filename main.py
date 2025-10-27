import os
from typing import List, Optional, Dict, Any

from fastapi import FastAPI, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import httpx
from bs4 import BeautifulSoup
from pypdf import PdfReader

import chromadb
from chromadb.config import Settings

# ======= Env & Config =======
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")
OPENAI_EMBED_MODEL = os.environ.get("OPENAI_EMBED_MODEL", "text-embedding-3-small")
CHROMA_DB_DIR = os.environ.get("CHROMA_DB_DIR", "./chroma_db")
CORS_ORIGINS = [o.strip() for o in os.environ.get("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()]

os.environ.setdefault("CHROMA_TELEMETRY_DISABLED", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

# ======= FastAPI =======
app = FastAPI(title="Laiyer API", version="1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ======= Vector DB (Chroma) =======
client = chromadb.Client(
    Settings(
        anonymized_telemetry=False,
        persist_directory=CHROMA_DB_DIR,
    )
)
COLLECTION_NAME = "laws"
collection = client.get_or_create_collection(
    name=COLLECTION_NAME,
    metadata={"hnsw:space": "cosine"},
)

# ======= Schemas =======
class QueryBody(BaseModel):
    question: str
    top_k: int = 3

class SearchBody(BaseModel):
    q: str
    top_k: int = 5

class IngestTextBody(BaseModel):
    id: str
    text: str
    metadata: Optional[Dict[str, Any]] = None

class DeleteBody(BaseModel):
    source_id: str  # could be 'ad-hoc' or a specific URL/source key


# ======= Helpers =======
def embed_texts(texts: List[str]) -> List[List[float]]:
    """
    Uses OpenAI embeddings via Chroma's built-in OpenAIEmbeddingFunction indirectly.
    We’ll request embedding through Chroma client; if you prefer direct OpenAI,
    swap this with explicit openai call and pass embeddings=... to add().
    """
    # Chroma 0.5.x prefers you to pass documents only and it will embed with default EF
    # but to keep full control over model, we will use collection.add with 'documents'
    # and let your Chroma server-side EF (default OpenAI) handle embedding using OPENAI_API_KEY/OPENAI_EMBED_MODEL envs.
    # If you configured a local embedding function, adjust here accordingly.
    # For safety: we return placeholder; Chroma will embed internally when adding documents only.
    # Returning [] because we do not pass embeddings param when adding.
    return []


def chunk(text: str, max_chars: int = 2000) -> List[str]:
    parts = []
    cur = []
    count = 0
    for para in text.splitlines():
        para = para.strip()
        if not para:
            continue
        if count + len(para) + 1 > max_chars and cur:
            parts.append("\n".join(cur))
            cur = [para]
            count = len(para)
        else:
            cur.append(para)
            count += len(para) + 1
    if cur:
        parts.append("\n".join(cur))
    return parts


def add_document(doc_id: str, text: str, metadata: Optional[Dict[str, Any]]):
    chunks = chunk(text)
    ids = [f"{doc_id}#chunk_{i}" for i in range(len(chunks))]
    metadatas = [
        dict(metadata or {}, source_id=metadata.get("url") if metadata and "url" in metadata else metadata.get("source_id", "ad-hoc"))
        for _ in chunks
    ]
    collection.add(ids=ids, documents=chunks, metadatas=metadatas)


# ======= Endpoints =======
@app.get("/")
def root():
    return {"status": "ok"}

@app.get("/health")
def health():
    return {"ok": True}

@app.get("/debug/collections")
def debug_collections():
    return {"collections": [c.name for c in client.list_collections()]}

@app.get("/debug/list")
def debug_list():
    # Summarize sources by metadata.source_id (url or 'ad-hoc')
    results = collection.get(include=["metadatas", "documents"], limit=10000)
    sources: Dict[str, Dict[str, Any]] = {}
    for md, doc in zip(results.get("metadatas", []), results.get("documents", [])):
        src = (md or {}).get("source_id", "ad-hoc")
        title = (md or {}).get("title")
        url = (md or {}).get("url")
        if src not in sources:
            sources[src] = {"source_id": src, "title": title, "url": url, "count": 0}
        sources[src]["count"] += 1
    return {"sources": list(sources.values())}

@app.post("/ingest/text")
def ingest_text(body: IngestTextBody):
    add_document(body.id, body.text, body.metadata or {})
    client.persist()
    return {"status": "ok", "id": body.id}

@app.post("/ingest/url")
def ingest_url(url: str = Form(...), source_id: Optional[str] = Form(None), title: Optional[str] = Form(None)):
    with httpx.Client(timeout=30) as s:
        resp = s.get(url)
        resp.raise_for_status()
        html = resp.text

    soup = BeautifulSoup(html, "lxml")
    page_title = title or (soup.title.string.strip() if soup.title and soup.title.string else url)

    # Grab visible text only (basic)
    for script in soup(["script", "style", "noscript"]):
        script.extract()
    text = soup.get_text(separator="\n")
    text = "\n".join([ln.strip() for ln in text.splitlines() if ln.strip()])

    meta = {"title": page_title, "url": url, "source_id": source_id or url}
    add_document(url, text, meta)
    client.persist()
    return {"status": "ok", "id": url, "title": page_title}

@app.post("/ingest/file")
async def ingest_file(file: UploadFile = File(...), title: Optional[str] = Form(None), source_id: Optional[str] = Form(None)):
    content = await file.read()
    text = ""
    if file.filename.lower().endswith(".pdf"):
        from io import BytesIO
        pdf = PdfReader(BytesIO(content))
        for page in pdf.pages:
            text += page.extract_text() or ""
            text += "\n"
    else:
        # treat as text
        text = content.decode("utf-8", errors="ignore")

    meta = {"title": title or file.filename, "source_id": source_id or f"file:{file.filename}"}
    add_document(file.filename, text, meta)
    client.persist()
    return {"status": "ok", "id": file.filename, "title": meta["title"]}

@app.post("/search")
def search(body: SearchBody):
    res = collection.query(query_texts=[body.q], n_results=body.top_k, include=["documents", "metadatas", "distances"])
    matches = []
    for doc, md, dist in zip(res.get("documents", [[]])[0], res.get("metadatas", [[]])[0], res.get("distances", [[]])[0]):
        matches.append({
            "title": (md or {}).get("title"),
            "url": (md or {}).get("url"),
            "distance": float(dist),
            "snippet": (doc or "")[:600],
            "source_id": (md or {}).get("source_id", "ad-hoc"),
        })
    return {"matches": matches}

@app.post("/query")
def query(body: QueryBody):
    # Retrieve top contexts
    res = collection.query(
        query_texts=[body.question],
        n_results=body.top_k,
        include=["documents", "metadatas", "distances"]
    )
    contexts = res.get("documents", [[]])[0]
    metas = res.get("metadatas", [[]])[0]
    dists = res.get("distances", [[]])[0]

    # Naive, deterministic “answer” synthesis from retrieved text
    # (You can swap this with an OpenAI call later if you prefer.)
    answer = ""
    if contexts:
        # Compose a short answer using the first context block
        first = contexts[0] or ""
        # Trim noisy header/footer if present
        answer = first[:650]

    sources = []
    for md, dist in zip(metas or [], dists or []):
        sources.append({
            "source_id": (md or {}).get("source_id", "ad-hoc"),
            "title": (md or {}).get("title"),
            "url": (md or {}).get("url"),
            "snippets": [],
            "distance": float(dist),
        })

    return {"answer": answer or "No answer found.", "sources": sources}

@app.post("/delete")
def delete(body: DeleteBody):
    # delete by metadata source_id
    results = collection.get(include=["metadatas", "ids"], limit=10000)
    ids_to_delete = []
    for md, _id in zip(results.get("metadatas", []), results.get("ids", [])):
        if (md or {}).get("source_id") == body.source_id:
            ids_to_delete.append(_id)
    if ids_to_delete:
        collection.delete(ids=ids_to_delete)
        client.persist()
    return {"status": "ok", "deleted": body.source_id}
