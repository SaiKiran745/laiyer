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
    base = "https://leginfo.legislature.ca.gov/faces/codes_displayText.xhtml?lawCode="
    codes = [
        "CIV", "PEN", "EVID", "BPC", "CORP", "CCP", "GOV",
        "HNC", "EDC", "INS", "LAB", "PROB", "VEH", "WAT", "HSC"
    ]
    for code in codes:
        url = f"{base}{code}"
        print(f"\n>>> Ingesting {url}")
        seed_url(url)
        time.sleep(3)

if __name__ == "__main__":
    main()
