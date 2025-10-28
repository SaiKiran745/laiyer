#!/usr/bin/env python3
import os, sys, time, json, random, urllib.parse
from typing import List, Set
import requests
from bs4 import BeautifulSoup

API_BASE   = os.environ.get("API_BASE", "https://laiyer.onrender.com")
ADMIN_TOKEN= os.environ.get("ADMIN_TOKEN", "laiyer123")
LEGINFO    = "https://leginfo.legislature.ca.gov"

# California law code keys used by leginfo
CA_CODES = [
    "BPC","CIV","CCP","COM","CORP","EDC","ELEC","EVID","FAM","FIN","FGC","FAC",
    "GOV","HNC","HSC","INS","LAB","MVC","PEN","PROB","PCC","PRC","PUC","RTC",
    "SHC","UIC","VEH","WAT","WIC"
]

TIMEOUT = 30
SLEEP_BETWEEN = (0.5, 1.2)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/124.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Cache-Control": "no-cache",
}

def http_get(url: str) -> str:
    r = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
    r.raise_for_status()
    return r.text

def ingest_url(url: str) -> dict:
    resp = requests.post(
        f"{API_BASE}/ingest/url",
        headers={"Content-Type": "application/json", "X-Admin-Token": ADMIN_TOKEN},
        data=json.dumps({"url": url}),
        timeout=TIMEOUT,
    )
    if resp.status_code >= 500:
        time.sleep(1.5)
        resp = requests.post(
            f"{API_BASE}/ingest/url",
            headers={"Content-Type": "application/json", "X-Admin-Token": ADMIN_TOKEN},
            data=json.dumps({"url": url}),
            timeout=TIMEOUT,
        )
    resp.raise_for_status()
    return resp.json()

def extract_targets_from_displaytext(html: str) -> List[str]:
    """
    On a codes_displayText page, pull ALL links to codes_displayText and codes_displaySection.
    These are the reliable, server-rendered links we want to ingest.
    """
    soup = BeautifulSoup(html, "lxml")
    out = []
    for a in soup.select('a[href*="codes_displayText.xhtml"], a[href*="codes_displaySection.xhtml"]'):
        href = a.get("href", "")
        if not href or href.startswith("#") or href.startswith("javascript:"):
            continue
        out.append(urllib.parse.urljoin(LEGINFO, href))
    return out

def crawl_one_code(code: str) -> List[str]:
    # THIS is the reliable page: server-rendered text with deep links inside.
    url = f"{LEGINFO}/faces/codes_displayText.xhtml?lawCode={code}"
    print(f"\n🟢 {code}: GET {url}")
    html = http_get(url)
    targets = extract_targets_from_displaytext(html)

    # Dedup while preserving order
    seen: Set[str] = set()
    uniq = []
    for u in targets:
        if u not in seen:
            seen.add(u)
            uniq.append(u)

    print(f"   → Found {len(uniq)} links on {code}")
    return uniq

def main():
    print("🔍 Seeding CA codes from codes_displayText pages…")
    # allow subset from CLI: python script.py PEN VEH
    codes = sys.argv[1:] if len(sys.argv) > 1 else CA_CODES

    total_links = 0
    total_added = 0

    # 1) ingest the base codes_displayText page for each code (so the whole index text is stored)
    for code in codes:
        base = f"{LEGINFO}/faces/codes_displayText.xhtml?lawCode={code}"
        try:
            print(f"\n📄 Ingest base page for {code}: {base}")
            res = ingest_url(base)
            title = res.get("title", "")
            print(f"   ✅ Base OK: added={res.get('added')}  title={title}")
            total_added += res.get("added", 0) or 1
        except requests.HTTPError as e:
            print(f"   ❌ Base HTTP {e.response.status_code} for {base}")
        except Exception as e:
            print(f"   ❌ Base error for {base}: {e}")

    # 2) crawl each code’s base page and ingest every deep link we find
    for code in codes:
        try:
            links = crawl_one_code(code)
        except requests.HTTPError as e:
            print(f"   ⚠️  {code}: HTTP error {e}")
            continue
        except Exception as e:
            print(f"   ⚠️  {code}: parse error {e}")
            continue

        total_links += len(links)
        for u in links:
            try:
                time.sleep(random.uniform(*SLEEP_BETWEEN))
                res = ingest_url(u)
                total_added += res.get("added", 0) or 1
                print(f"      ✅ {code} ingest OK: {u}  (+{res.get('added', 0) or 1})")
            except requests.HTTPError as e:
                print(f"      ❌ {code} HTTP {e.response.status_code}: {u}")
            except Exception as e:
                print(f"      ❌ {code} error {u}: {e}")

    print(f"\n✅ Done. Scanned {len(codes)} codes, found {total_links} deep links, ingested ~{total_added} items.")

if __name__ == "__main__":
    main()
