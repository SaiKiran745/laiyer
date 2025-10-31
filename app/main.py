# app/main.py
import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from app.routes.ask import router as ask_router
from app.routes.search import router as search_router  # your existing search
from app.routes.ingest import router as ingest_router  # already blocks when ENABLE_INGEST=false

app = FastAPI(title="Laiyer API")

# CORS: allow your site origin(s)
origins = os.getenv("ALLOWED_ORIGINS", "*").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins if origins != ["*"] else ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# API routes
app.include_router(ask_router)
app.include_router(search_router)
app.include_router(ingest_router)

# Static site
app.mount("/", StaticFiles(directory="static", html=True), name="static")
