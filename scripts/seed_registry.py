import os, sys, requests, json

API_BASE = os.getenv("API_BASE", "http://127.0.0.1:8000")  # DEFAULT TO LOCAL
ADMIN_TOKEN = os.getenv("ADMIN_TOKEN", "laiyer123")

HEADERS = {"Content-Type": "application/json", "X-Admin-Token": ADMIN_TOKEN}

SECTIONS = [
    {
        "url": "https://leginfo.legislature.ca.gov/faces/codes_displaySection.xhtml?lawCode=PEN&sectionNum=118",
        "title": "California Penal Code § 118 (Perjury)",
    },
    {
        "url": "https://leginfo.legislature.ca.gov/faces/codes_displaySection.xhtml?lawCode=VEH&sectionNum=23152",
        "title": "California Vehicle Code § 23152 (DUI)",
    },
    {
        "url": "https://leginfo.legislature.ca.gov/faces/codes_displaySection.xhtml?lawCode=PEN&sectionNum=484",
        "title": "California Penal Code § 484 (Theft)",
    },
]

def post_json(path, payload):
    url = f"{API_BASE}{path}"
    r = requests.post(url, headers=HEADERS, json=payload, timeout=60)
    try:
        r.raise_for_status()
    except Exception:
        print("ERROR:", r.status_code, r.text)
        raise
    return r.json()

def main():
    print(f"Seeding API_BASE = {API_BASE}")
    # sanity: require ingest enabled on server
    try:
        info = requests.get(f"{API_BASE}/debug/info", timeout=15).json()
        if not info.get("ENABLE_INGEST"):
            print("ERROR: Server has ENABLE_INGEST = false. Export ENABLE_INGEST=true and restart server.")
            sys.exit(1)
    except Exception as e:
        print("ERROR: cannot reach /debug/info:", e)
        sys.exit(1)

    for s in SECTIONS:
        print(f"Ingesting: {s['title']} ...")
        res = post_json("/ingest/url", {"url": s["url"], "title": s["title"]})
        print(res)

    print("Done.")
    print("Now check:", f"{API_BASE}/debug/list")

if __name__ == "__main__":
    main()
