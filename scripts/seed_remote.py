import os, sys, httpx

BASE = os.environ.get("API_BASE", "http://127.0.0.1:8000")

def ingest_url(url: str, title: str = ""):
    with httpx.Client(timeout=30) as s:
        data = {"url": url}
        if title:
            data["title"] = title
        r = s.post(f"{BASE}/ingest/url", data=data)
        r.raise_for_status()
        print("OK ", url, " -> ", r.json())

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: API_BASE=https://your-service.onrender.com python scripts/seed_remote.py urls.txt")
        sys.exit(1)
    path = sys.argv[1]
    with open(path) as f:
        for line in f:
            u = line.strip()
            if not u or u.startswith("#"):
                continue
            try:
                ingest_url(u)
            except Exception as e:
                print("ERR", u, "->", e)
