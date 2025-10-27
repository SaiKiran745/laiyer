#!/usr/bin/env python3
import os, sys, json, time, hashlib
from typing import List, Dict
import requests
from bs4 import BeautifulSoup

API_BASE = os.environ.get("API_BASE", "https://laiyer.onrender.com")
ADMIN_TOKEN = os.environ.get("ADMIN_TOKEN")
REGISTRY = sys.argv[1] if len(sys.argv) > 1 else "scripts/registry.json"
SLEEP_BETWEEN = float(os.environ.get("SEED_BACKOFF_SEC", "0.4"))

if not ADMIN_TOKEN:
    print("ERROR: set ADMIN_TOKEN in your environment.", file=sys.stderr)
    sys.exit(1)

HEADERS_JSON = {
    "Content-Type": "application/json",
    "X-Admin-Token": ADMIN_TOKEN,
}

def scrape_clean(url: str) -> (str, str):
    r = requests.get(url, timeout=45)
    r.raise_for_status()
    html = r.text
    soup = BeautifulSoup(html, "lxml")
    title = (soup.title.text.strip() if soup.title else url)
    for bad in soup(["script", "style", "noscript"]):
        bad.decompose()
    text = " ".join(soup.get_text(" ").split())
    return title, text

def chunk_text(text: str, max_chars: int = 6000) -> List[str]:
    out, i, n = [], 0, len(text)
    while i < n:
        j = min(i + max_chars, n)
        out.append(text[i:j])
        i = j
    return out or [""]

def embed_and_add(url: str, source_id: str, title_override: str = None) -> Dict:
    # We do embedding server-side by calling API /ingest/url (admin gated)
    payload = {"url": url, "source_id": source_id}
    if title_override:
        payload["title"] = title_override
    res = requests.post(f"{API_BASE}/ingest/url", headers=HEADERS_JSON, json=payload, timeout=120)
    if res.status_code >= 400:
        raise RuntimeError(f"{res.status_code} {res.text}")
    return res.json()

def main():
    with open(REGISTRY, "r", encoding="utf-8") as f:
        reg = json.load(f)

    groups = []
    if "federal" in reg: groups.append(("federal", reg["federal"]))
    if "states"  in reg: groups.append(("states",  reg["states"]))

    for label, entries in groups:
        print(f"==> Processing group: {label} ({len(entries)} entries)")
        for entry in entries:
            name = entry.get("name", "Unnamed")
            source_id = entry.get("source_id") or name
            urls = entry.get("urls", [])
            if not urls:
                print(f"SKIP {name}: no urls")
                continue
            for u in urls:
                try:
                    res = embed_and_add(u, source_id, title_override=name)
                    added = res.get("added")
                    print(f"OK  {u}  -> added={added} source_id={source_id}")
                except Exception as e:
                    print(f"ERR {u}  -> {e}", file=sys.stderr)
                time.sleep(SLEEP_BETWEEN)

    # show summary
    try:
        r = requests.get(f"{API_BASE}/debug/list", headers=HEADERS_JSON, timeout=30)
        print("==> Summary:", r.text)
    except Exception:
        pass

if __name__ == "__main__":
    main()
