# app/main.py
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.routes_ask import router as ask_router   # add this near the top with other imports
app.include_router(ask_router)                    # add this after your other include_router lines

from app.routes_ingest import router as ingest_router           # if you already have it
from app.routes_debug import router as debug_router             # if you already have it
from app.routes_search import router as search_router           # if you already have it
from app.routes_ask import router as ask_router                 

app = FastAPI(title="Laiyer", version="0.1.0")

# CORS (tweak as needed)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def root():
    return {"ok": True}

# Routers
app.include_router(debug_router)
app.include_router(ingest_router)
app.include_router(search_router)
app.include_router(ask_router)
