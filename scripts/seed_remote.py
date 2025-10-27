#!/usr/bin/env python3
import os, sys, json, requests, time

API_BASE = os.environ.get("API_BASE", "https://laiyer.onrender.com")
ADMIN_TOKEN = os.environ.get("ADMIN_TOKEN")

if not ADMIN_TOKEN:
    print("ERROR: set ADMIN_TOKEN in your environment.", file=sys.stderr)
    sys.exit(1)

headers = {
    "Content-Type": "application/json",
    "X-Admin-Token": ADMIN_TOKEN,
}

def seed_url(url: str, source_id: str | None = None, title: str | None = None):
    payload = {"url": url}
    if source_id: payload["source_id"] = source_id
    if title: payload["title"] = title
    r = requests.post(f"{API_BASE}/ingest/url", headers=headers, json=payload, timeout=90)
    r.raise_for_status()
    return r.json()

def main():
    if len(sys.argv) == 2 and sys.argv[1].endswith(".txt"):
        with open(sys.argv[1], "r", encoding="utf-8") as f:
            for line in f:
                u = line.strip()
                if not u or u.startswith("#"): continue
                try:
                    res = seed_url(u)
                    print(f"OK  {u}  ->  {json.dumps(res, ensure_ascii=False)}")
                except Exception as e:
                    print(f"ERR {u}  ->  {e}", file=sys.stderr)
                time.sleep(0.4)
    elif len(sys.argv) >= 2:
        u = sys.argv[1]
        sid = sys.argv[2] if len(sys.argv) >= 3 else None
        title = sys.argv[3] if len(sys.argv) >= 4 else None
        print(json.dumps(seed_url(u, sid, title), ensure_ascii=False))
    else:
        print("Usage:")
        print("  python scripts/seed_remote.py urls.txt")
        print("  python scripts/seed_remote.py <url> [source_id] [title]")

if __name__ == "__main__":
    main()
