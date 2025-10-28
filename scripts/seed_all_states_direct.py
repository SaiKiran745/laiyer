import requests
import time

API_BASE = "https://laiyer.onrender.com"
ADMIN_TOKEN = "laiyer123"

# ✅ Known static law code index URLs (official sites + federal)
LAW_SOURCES = {
    "federal": [
        "https://www.law.cornell.edu/uscode/text/1",
        "https://www.law.cornell.edu/uscode/text/2",
        "https://www.law.cornell.edu/uscode/text/3",
        "https://www.law.cornell.edu/uscode/text/4",
        "https://www.law.cornell.edu/uscode/text/5",
        "https://www.law.cornell.edu/uscode/text/6",
        "https://www.law.cornell.edu/uscode/text/7",
        "https://www.law.cornell.edu/uscode/text/8",
        "https://www.law.cornell.edu/uscode/text/9",
        "https://www.law.cornell.edu/uscode/text/10",
        "https://www.law.cornell.edu/uscode/text/11",
        "https://www.law.cornell.edu/uscode/text/12",
        "https://www.law.cornell.edu/uscode/text/13",
        "https://www.law.cornell.edu/uscode/text/14",
        "https://www.law.cornell.edu/uscode/text/15",
        "https://www.law.cornell.edu/uscode/text/16",
        "https://www.law.cornell.edu/uscode/text/17",
        "https://www.law.cornell.edu/uscode/text/18",
        "https://www.law.cornell.edu/uscode/text/19",
        "https://www.law.cornell.edu/uscode/text/20",
        "https://www.law.cornell.edu/uscode/text/21",
        "https://www.law.cornell.edu/uscode/text/22",
        "https://www.law.cornell.edu/uscode/text/23",
        "https://www.law.cornell.edu/uscode/text/24",
        "https://www.law.cornell.edu/uscode/text/25",
        "https://www.law.cornell.edu/uscode/text/26",
        "https://www.law.cornell.edu/uscode/text/27",
        "https://www.law.cornell.edu/uscode/text/28",
        "https://www.law.cornell.edu/uscode/text/29",
        "https://www.law.cornell.edu/uscode/text/30",
        "https://www.law.cornell.edu/uscode/text/31",
        "https://www.law.cornell.edu/uscode/text/32",
        "https://www.law.cornell.edu/uscode/text/33",
        "https://www.law.cornell.edu/uscode/text/34",
        "https://www.law.cornell.edu/uscode/text/35",
        "https://www.law.cornell.edu/uscode/text/36",
        "https://www.law.cornell.edu/uscode/text/37",
        "https://www.law.cornell.edu/uscode/text/38",
        "https://www.law.cornell.edu/uscode/text/39",
        "https://www.law.cornell.edu/uscode/text/40",
        "https://www.law.cornell.edu/uscode/text/41",
        "https://www.law.cornell.edu/uscode/text/42",
        "https://www.law.cornell.edu/uscode/text/43",
        "https://www.law.cornell.edu/uscode/text/44",
        "https://www.law.cornell.edu/uscode/text/45",
        "https://www.law.cornell.edu/uscode/text/46",
        "https://www.law.cornell.edu/uscode/text/47",
        "https://www.law.cornell.edu/uscode/text/48",
        "https://www.law.cornell.edu/uscode/text/49",
        "https://www.law.cornell.edu/uscode/text/50",
        "https://www.law.cornell.edu/uscode/text/51",
        "https://www.law.cornell.edu/uscode/text/52",
        "https://www.law.cornell.edu/uscode/text/54"
    ],
    "california": [
        "https://leginfo.legislature.ca.gov/faces/codes_displayText.xhtml?lawCode=PEN",
        "https://leginfo.legislature.ca.gov/faces/codes_displayText.xhtml?lawCode=VEH",
        "https://leginfo.legislature.ca.gov/faces/codes_displayText.xhtml?lawCode=CIV",
        "https://leginfo.legislature.ca.gov/faces/codes_displayText.xhtml?lawCode=GOV",
        "https://leginfo.legislature.ca.gov/faces/codes_displayText.xhtml?lawCode=HSC",
        "https://leginfo.legislature.ca.gov/faces/codes_displayText.xhtml?lawCode=INS",
        "https://leginfo.legislature.ca.gov/faces/codes_displayText.xhtml?lawCode=EDC",
        "https://leginfo.legislature.ca.gov/faces/codes_displayText.xhtml?lawCode=LAB",
        "https://leginfo.legislature.ca.gov/faces/codes_displayText.xhtml?lawCode=WAT",
        "https://leginfo.legislature.ca.gov/faces/codes_displayText.xhtml?lawCode=CORP",
        "https://leginfo.legislature.ca.gov/faces/codes_displayText.xhtml?lawCode=EVID",
        "https://leginfo.legislature.ca.gov/faces/codes_displayText.xhtml?lawCode=CCP",
        "https://leginfo.legislature.ca.gov/faces/codes_displayText.xhtml?lawCode=PROB"
    ]
}

def seed_url(url):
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
        time.sleep(0.5)
    except Exception as e:
        print(f"⚠️ Error ingesting {url}: {e}")

def main():
    total = 0
    for state, urls in LAW_SOURCES.items():
        print(f"\n🟩 Seeding {state.upper()} laws...")
        for u in urls:
            seed_url(u)
            total += 1
    print(f"\n✅ Finished seeding {total} law sources total.")

if __name__ == "__main__":
    main()
