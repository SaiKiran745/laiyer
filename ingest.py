from dotenv import load_dotenv
import os
import glob
import chromadb
from openai import OpenAI
from chromadb.config import Settings
load_dotenv()

OPENAI_EMBED_MODEL = os.getenv("OPENAI_EMBED_MODEL", "text-embedding-3-small")
CHROMA_PATH = os.getenv("CHROMA_PATH", "./chroma_db")
COLLECTION_NAME = os.getenv("COLLECTION_NAME", "laws")

os.environ.setdefault("CHROMA_TELEMETRY_DISABLED", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

oa = OpenAI()
chroma = chromadb.PersistentClient(
    path=CHROMA_PATH,
    settings=Settings(anonymized_telemetry=False)
)
collection = chroma.get_or_create_collection(name=COLLECTION_NAME)

def embed(texts):
    out = oa.embeddings.create(model=OPENAI_EMBED_MODEL, input=texts)
    return [d.embedding for d in out.data]

def seed_single():
    text = (
        "18 U.S.C. § 1001 — Statements or entries generally.\n"
        "Whoever, in any matter within the jurisdiction of the executive, legislative, or judicial branch of the Government of the United States, "
        "knowingly and willfully falsifies, conceals, or covers up a material fact, or makes any materially false, fictitious, or fraudulent statement or representation, "
        "shall be fined or imprisoned not more than 5 years."
    )
    embs = embed([text])
    collection.upsert(
        ids=["section_1001"],
        documents=[text],
        metadatas=[{"title": "18 U.S.C. § 1001", "source": "seed"}],
        embeddings=embs,
    )
    print("Seeded: section_1001")

def ingest_folder():
    folder = "data/laws"
    paths = sorted(glob.glob(os.path.join(folder, "*.txt")))
    if not paths:
        print(f"No .txt files found in {folder} (skipping).")
        return

    docs, ids, metas = [], [], []
    for p in paths:
        with open(p, "r", encoding="utf-8") as f:
            txt = f.read().strip()
            if not txt:
                continue
            doc_id = os.path.splitext(os.path.basename(p))[0]
            docs.append(txt)
            ids.append(doc_id)
            metas.append({"source": "file", "path": p})

    embs = embed(docs)
    collection.upsert(ids=ids, documents=docs, metadatas=metas, embeddings=embs)
    print(f"Ingested {len(ids)} files from {folder}")

if __name__ == "__main__":
    seed_single()
    ingest_folder()
    print("✅ Ingest complete.")
