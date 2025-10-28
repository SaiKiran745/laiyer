import requests
import time
from bs4 import BeautifulSoup

API_BASE = "https://laiyer.onrender.com"
ADMIN_TOKEN = "laiyer123"

BASE_URL = "https://law.justia.com/codes/california/"

def get_california_codes():
    """Fetch all California code URLs from the Justia index page."""
    print("🔍 Fetching California law index...")
    r = requests.get(BASE_URL, timeout=20)
    soup = BeautifulSoup(r.text, "html.parser")
    links = []
    for a in soup.select("a[href^='/codes/california/']"):
        href = a["href"]
        if href.count("/") == 4 and href.endswith("/"):  # Only top-level codes
            links.append("https://law.justia.com" + href)
    links = sorted(set(links))
    print(f"✅ Found {len(links)} California code categories.")
    return links

def seed_url(url):
    """Send each law URL to Laiyer backend for ingestion."""
    try:
        r = requests.post(
            f"{API_BASE}/ingest/url",
            headers={
                "Content-Type": "application/json",
                "X-Admin-Token": ADMIN_TOKEN,
            },
            json={"url": url},
            timeout=60,
        )
        print(f"{url} → {r.status_code}")
        if r.status_code == 200:
            time.sleep(0.5)
    except Exception as e:
        print(f"⚠️ Error ingesting {url}: {e}")

def main():
    codes = get_california_codes()
    for u in codes:
        seed_url(u)
    print("✅ Finished seeding all California codes.")

if __name__ == "__main__":
    main()
