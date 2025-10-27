#!/usr/bin/env python3
import argparse
import json
import os
import sys
import httpx

def main():
    apibase = os.environ.get("API_BASE")
    token = os.environ.get("ADMIN_TOKEN")

    p = argparse.ArgumentParser(description="Seed remote Laiyer API with URLs")
    p.add_argument("url_file", help="Text file with one URL per line")
    p.add_argument("--api-base", default=apibase, help="API base, e.g. https://laiyer.onrender.com")
    p.add_argument("--token", default=token, help="Admin token for X-Admin-Token header")
    args = p.parse_args()

    if not args.api_base:
        print("ERROR: --api-base or API_BASE env is required", file=sys.stderr); sys.exit(2)
    if not args.token:
        print("ERROR: --token or ADMIN_TOKEN env is required", file=sys.stderr); sys.exit(2)

    headers = {"Content-Type":"application/json", "X-Admin-Token": args.token}

    with open(args.url_file, "r") as f:
        urls = [ln.strip() for ln in f if ln.strip() and not ln.strip().startswith("#")]

    with httpx.Client(timeout=60) as s:
        for u in urls:
            try:
                r = s.post(f"{args.api_base.rstrip('/')}/ingest/url", headers=headers, json={"url": u})
                r.raise_for_status()
                print("OK ", u, " -> ", r.text)
            except Exception as e:
                print("ERR", u, " -> ", e, file=sys.stderr)

if __name__ == "__main__":
    main()
