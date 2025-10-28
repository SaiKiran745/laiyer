import requests
import time
from bs4 import BeautifulSoup

API_BASE = "https://laiyer.onrender.com"
ADMIN_TOKEN = "laiyer123"

ROBOTS_URL = "https://law.justia.com/robots.txt"

def get_all_sitemap_urls():
    """Extract all sitemap URLs from Justia's robots.txt."""
    print("🔍 Fetching sitemap list from robots.txt...")
    r = requests.get(ROBOTS_URL, timeout=15)
    urls = []
    for line in r.text.splitlines():
        if line.lower().startswith("sitemap:"):
            u = line.split(":", 1)[1].strip()
            if "codes" in u or "us" in u:
                urls.append(u)
    print(f"✅ Found {len(urls)} sitemap URLs.")
    return urls

def get_law_pages_from_sitemap(url):
    """Parse a sitemap and collect individual law pages."""
    urls = []
    try:
        r = requests.get(url, timeout=20)
        soup = BeautifulSoup(r.text, "xml")
        for loc in soup.find_all("loc"):
            link = loc.text.strip()
            if "/codes/" in link:
                urls.append(link)
    except Exception as e:
        print(f"⚠️ Error parsing {url}: {e}")
    return urls

def seed_url(url):
    """Send each law URL to Laiyer backend."""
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
    sitemap_urls = get_all_sitemap_urls()
    for sm in sitemap_urls:
        print(f"\n🟢 Crawling {sm} ...")
        pages = get_law_pages_from_sitemap(sm)
        print(f"Found {len(pages)} law pages.")
        for u in pages[:10]:  # test limit
            seed_url(u)
        print(f"✅ Finished {sm}")

if __name__ == "__main__":
    main()
