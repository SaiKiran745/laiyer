import requests
import time

API_BASE = "https://laiyer.onrender.com"
ADMIN_TOKEN = "laiyer123"

def seed_url(url: str):
    r = requests.post(
        f"{API_BASE}/ingest/url",
        headers={
            "Content-Type": "application/json",
            "X-Admin-Token": ADMIN_TOKEN
        },
        json={"url": url}
    )
    print(url, "->", r.status_code, r.text)

def main():
    for i in range(1, 55):  # Titles 1–54
        url = f"https://www.law.cornell.edu/uscode/text/{i}"
        print(f"\n>>> Ingesting {url}")
        seed_url(url)
        time.sleep(3)  # polite delay to avoid rate-limits

if __name__ == "__main__":
    main()
