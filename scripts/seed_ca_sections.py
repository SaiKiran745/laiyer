import requests
import time

API_BASE = "https://laiyer.onrender.com"
ADMIN_TOKEN = "laiyer123"

# Key California penal sections (you can expand later)
CA_SECTIONS = [
    # Perjury
    "https://leginfo.legislature.ca.gov/faces/codes_displaySection.xhtml?lawCode=PEN&sectionNum=118",
    # DUI
    "https://leginfo.legislature.ca.gov/faces/codes_displaySection.xhtml?lawCode=VEH&sectionNum=23152",
    # Theft
    "https://leginfo.legislature.ca.gov/faces/codes_displaySection.xhtml?lawCode=PEN&sectionNum=484",
    # Domestic violence
    "https://leginfo.legislature.ca.gov/faces/codes_displaySection.xhtml?lawCode=PEN&sectionNum=273.5"
]

def seed_url(url):
    r = requests.post(
        f"{API_BASE}/ingest/url",
        headers={
            "Content-Type": "application/json",
            "X-Admin-Token": ADMIN_TOKEN
        },
        json={"url": url}
    )
    print(f"{url} → {r.status_code} {r.text}")
    time.sleep(2)

def main():
    for url in CA_SECTIONS:
        seed_url(url)

if __name__ == "__main__":
    main()
