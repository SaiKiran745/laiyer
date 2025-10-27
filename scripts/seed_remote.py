import sys
import json
import httpx

API = "https://laiyer.onrender.com"

def ingest_url(url: str, source_id: str | None = None):
    payload = {"url": url}
    if source_id:
        payload["source_id"] = source_id
    with httpx.Client(timeout=60) as s:
        r = s.post(f"{API}/ingest/url", json=payload)
        r.raise_for_status()
        return r.json()

def main():
    if len(sys.argv) < 2:
        print("Usage: python scripts/seed_remote.py urls.txt")
        sys.exit(1)
    path = sys.argv[1]
    with open(path, "r") as f:
        for line in f:
            url = line.strip()
            if not url or url.startswith("#"):
                continue
            try:
                resp = ingest_url(url)
                print("OK ", url, " -> ", json.dumps(resp))
            except Exception as e:
                print("ERR", url, " -> ", e)

if __name__ == "__main__":
    main()
