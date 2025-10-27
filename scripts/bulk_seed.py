# scripts/bulk_seed.py
import sys
import requests
import time
import os

API = os.environ.get("LAIYER_API", "http://127.0.0.1:8000")
UA  = "Mozilla/5.0 (compatible; LaiyerRAG/0.3; +https://example.local)"

def seed_url(u: str):
    try:
        r = requests.post(
            f"{API}/ingest/url",
            json={"url": u},
            headers={"User-Agent": UA, "Content-Type": "application/json"},
            timeout=60,
        )
        if r.ok:
            j = r.json()
            title = j.get("title") or j.get("id") or u
            print(f"OK  {u}  -> id={j.get('id', u)} title={title}")
        else:
            print(f"ERR {u}  -> {r.status_code}: {r.text}")
    except Exception as e:
        print(f"ERR {u}  -> {e}")

def main(file_with_urls: str):
    with open(file_with_urls, "r") as fh:
        for line in fh:
            u = line.strip()
            if not u or u.startswith("#"):
                continue
            seed_url(u)
            time.sleep(0.8)  # be nice to source sites

if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python scripts/bulk_seed.py urls.txt")
        sys.exit(1)
    main(sys.argv[1])
