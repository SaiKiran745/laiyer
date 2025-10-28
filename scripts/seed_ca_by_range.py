#!/usr/bin/env python3
import os
import sys
import time
import json
import argparse
from typing import List, Tuple
from concurrent.futures import ThreadPoolExecutor, as_completed
import requests

API_BASE = os.environ.get("API_BASE", "https://laiyer.onrender.com")
ADMIN_TOKEN = os.environ.get("ADMIN_TOKEN")

HEADERS = {
    "Content-Type": "application/json",
    "X-Admin-Token": ADMIN_TOKEN or ""
}

SESSION = requests.Session()
SESSION.headers.update(HEADERS)
TIMEOUT = 20

def parse_ranges(ranges: List[str]) -> List[int]:
    nums = set()
    for token in ranges:
        parts = [p.strip() for p in token.split(",") if p.strip()]
        for p in parts:
            if "-" in p:
                a, b = p.split("-", 1)
                a, b = int(a.strip()), int(b.strip())
                if a > b:
                    a, b = b, a
                nums.update(range(a, b + 1))
            else:
                nums.add(int(p))
    return sorted(nums)

def ingest_url(url: str) -> Tuple[bool, str, int]:
    try:
        resp = SESSION.post(
            f"{API_BASE}/ingest/url",
            data=json.dumps({"url": url}),
            timeout=TIMEOUT,
        )
        if resp.status_code in (401, 403):
            return (False, f"Unauthorized (check ADMIN_TOKEN) [{resp.status_code}]", 0)
        if resp.status_code >= 500:
            return (False, f"Server error {resp.status_code}", 0)
        resp.raise_for_status()
        data = resp.json()
        title = data.get("title") or data.get("source_id") or url
        added = int(data.get("added") or 0)
        return (True, title, added)
    except requests.RequestException as e:
        return (False, f"HTTP error: {e}", 0)
    except Exception as e:
        return (False, f"Error: {e}", 0)

def worker(code: str, section: int, delay_ms: int) -> Tuple[int, bool, str, int]:
    url = f"https://leginfo.legislature.ca.gov/faces/codes_displaySection.xhtml?lawCode={code}&sectionNum={section}"
    ok, title, added = ingest_url(url)
    time.sleep(delay_ms / 1000.0)
    return (section, ok, title, added)

def chunked(lst: List[int], size: int) -> List[List[int]]:
    return [lst[i:i+size] for i in range(0, len(lst), size)]

def main():
    parser = argparse.ArgumentParser(description="Seed CA code sections by numeric range(s).")
    parser.add_argument("code", help="CA code key (e.g., PEN, VEH, BPC, HSC, CIV, CCP, etc.)")
    parser.add_argument("ranges", nargs="+", help="Ranges like 100-140 23150-23160 484 487-489")
    parser.add_argument("--concurrency", type=int, default=6, help="Parallel workers (default 6)")
    parser.add_argument("--delay-ms", type=int, default=150, help="Per-request delay in ms (default 150)")
    parser.add_argument("--batch-size", type=int, default=200, help="Sections per batch for progress (default 200)")
    args = parser.parse_args()

    if not ADMIN_TOKEN:
        print("ERROR: ADMIN_TOKEN not set. Run:\n  export ADMIN_TOKEN=\"laiyer123\"\n", file=sys.stderr)
        sys.exit(2)

    code = args.code.strip().upper()
    sections = parse_ranges(args.ranges)
    total = len(sections)
    if total == 0:
        print("No sections parsed from ranges.")
        return

    print(f"🔎 Seeding California {code} sections via direct section URLs")
    print(f"API_BASE = {API_BASE}")
    print(f"Total sections to try: {total}  | concurrency={args.concurrency} | delay={args.delay_ms}ms")

    started = time.time()
    done = 0
    ok_cnt = 0
    added_total = 0
    failures = []

    for batch_idx, batch in enumerate(chunked(sections, args.batch_size), start=1):
        print(f"\n— Batch {batch_idx} — sections {batch[0]} … {batch[-1]} (count={len(batch)})")
        with ThreadPoolExecutor(max_workers=args.concurrency) as ex:
            futs = [ex.submit(worker, code, s, args.delay_ms) for s in batch]
            for f in as_completed(futs):
                section, ok, title, added = f.result()
                done += 1
                if ok:
                    ok_cnt += 1
                    added_total += added
                    if added > 0:
                        print(f"  ✅ {code} {section}: +{added}  [{title}]")
                    else:
                        print(f"  ▫️ {code} {section}: ok (added={added})")
                else:
                    failures.append(section)
                    print(f"  ❌ {code} {section}: failed")

        elapsed = time.time() - started
        rate = done / elapsed if elapsed > 0 else 0.0
        print(f"   ↳ Progress: {done}/{total} ok={ok_cnt} added={added_total} failures={len(failures)}"
              f"  | {rate:0.2f} sections/sec")

    print("\n✅ Done.")
    print(f"Total tried: {total} | OK: {ok_cnt} | Added chunks: {added_total} | Failures: {len(failures)}")
    if failures:
        print(f"Failed sections (first 30): {failures[:30]}")

if __name__ == "__main__":
    main()
