#!/usr/bin/env python3
# scripts/ask_cli.py
import os, sys, re, json, textwrap, warnings
import requests
from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning

# Silence the noisy XML/HTML warning from leginfo pages
warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)

API_BASE = os.getenv("API_BASE", "https://laiyer.onrender.com")
ADMIN_TOKEN = os.getenv("ADMIN_TOKEN", "laiyer123")

HDRS = {"Content-Type": "application/json", "X-Admin-Token": ADMIN_TOKEN}

# ---------- HTTP helpers ----------
def post_search(q: str, limit: int = 5):
    r = requests.post(f"{API_BASE}/search", headers=HDRS, json={"q": q, "limit": limit}, timeout=30)
    r.raise_for_status()
    data = r.json()
    matches = data.get("matches", []) or data.get("results", []) or []
    # de-dupe by source_id/url, keep order
    seen, deduped = set(), []
    for m in matches:
        key = m.get("source_id") or m.get("url")
        if key and key not in seen:
            seen.add(key)
            deduped.append(m)
    return deduped

def fetch_html(url: str) -> str:
    r = requests.get(url, timeout=30)
    r.raise_for_status()
    return r.text

# ---------- extraction ----------
def _slice_at_section(raw_text: str, sec_num: str) -> str:
    """
    On leginfo, pages include lots of nav/header text. This slices the text
    from the *actual* section start, e.g. "118." or "23152." onward.
    """
    # e.g., "23152." (start of section body)
    patt_list = [
        rf"\b{re.escape(sec_num)}\.\s",      # 23152.  / 118.
        rf"§\s*{re.escape(sec_num)}\b",      # § 23152  (rare on leginfo, but cheap to try)
    ]
    for patt in patt_list:
        m = re.search(patt, raw_text)
        if m:
            return raw_text[m.start():].strip()
    return raw_text.strip()

def extract_leginfo_text(html: str, sec_num: str | None) -> str:
    """
    Heuristics tuned for leginfo 'codes_displaySection.xhtml'.
    1) Prefer main content containers.
    2) Strip obvious boilerplate.
    3) Slice at the section number (e.g., '23152.') to avoid nav text contaminating summaries.
    """
    soup = BeautifulSoup(html, "lxml")

    # Likely content blocks in leginfo
    selects = [
        "#content",
        "#colcenter",
        "div#section",
        "div#codes_content",
        "div#maincontent",
        "article",
        "pre",
        "main",
    ]
    blocks = [soup.select_one(s) for s in selects]
    blocks = [b for b in blocks if b and b.get_text(strip=True)]

    if not blocks:
        # fall back to the largest texty block
        divs = sorted(soup.find_all(["div","section","main","pre"]),
                      key=lambda d: len(d.get_text(strip=True)), reverse=True)
        text = (divs[0].get_text(" ", strip=True) if divs else soup.get_text(" ", strip=True))
    else:
        # take the largest candidate
        text = max(blocks, key=lambda n: len(n.get_text(" ", strip=True))).get_text(" ", strip=True)

    # remove common nav boilerplate
    text = re.sub(r"skip to content.*?Favorites\s+", " ", text, flags=re.I)
    text = re.sub(r"Quick Search:.*?California Law\s*>>\s*>>\s*", " ", text, flags=re.I)
    text = re.sub(r"\s{2,}", " ", text).strip()

    # Slice at the section’s own heading if we know it (prevents 484→485 confusion)
    if sec_num:
        text = _slice_at_section(text, sec_num)

    return text

# ---------- summarization ----------
def summarize_to_answer(q: str, text: str, sec_num: str | None) -> str:
    """
    Very light extractive summary tailored for statutes:
    - Prefer subsection bullets (a), (b), ...
    - Otherwise first few sentences after the section line.
    """
    # Split into pseudo-lines; keep order; strip empties
    lines = [l.strip() for l in re.split(r"[\n]", text) if l.strip()]

    # If the first line is a long header blob, try to jump to the first paragraph after "<sec>."
    if sec_num:
        sec_pat = rf"^{re.escape(sec_num)}\."
        for i, l in enumerate(lines):
            if re.search(sec_pat, l):
                lines = lines[i:]  # start at the section number line
                break

    # Prefer subsection lines like "(a) ...", "(b) ..."
    subs = [l for l in lines if re.match(r"^\(?[a-z0-9]\)", l)]
    picked = subs[:6] if subs else lines[:5]

    body = "\n".join(f"- {l}" for l in picked)
    return f"Question: {q}\nAnswer (extract):\n{body}"

# ---------- main ask flow ----------
def parse_code_and_section(q: str):
    """
    Returns (LAWCODE, SECTION) if the query specifies one, else (None, None).
    Accepts 'PEN 118', 'VEH 23152', 'Gov 6254' etc. (2–4 uppercase letters typical on leginfo).
    """
    m = re.search(r"\b([A-Z]{2,5})\s*([0-9]+(?:\.[0-9]+)?)\b", q)
    if m:
        return m.group(1), m.group(2)
    return None, None

def ask(q: str, limit: int = 5):
    # If user named a specific code+section, fetch the *canonical* URL first (don’t rely on semantic search)
    lawcode, sec = parse_code_and_section(q)

    exact_url = None
    if lawcode and sec:
        exact_url = f"https://leginfo.legislature.ca.gov/faces/codes_displaySection.xhtml?lawCode={lawcode}&sectionNum={sec}"
        try:
            html = fetch_html(exact_url)
            text = extract_leginfo_text(html, sec)
            if len(text) > 100:
                short = summarize_to_answer(q, text, sec)
                return {"answer": short, "citation": exact_url}
        except Exception:
            # fall back to search if direct fetch fails
            exact_url = None

    # Otherwise: use your /search, then fetch the top hit
    matches = post_search(q, limit=limit)
    if not matches:
        return {"answer": "No results.", "citation": None}

    url = matches[0].get("url") or matches[0].get("source_id")
    html = fetch_html(url)
    text = extract_leginfo_text(html, sec)

    # Self-correct ONCE if user named a section but the body we got doesn't actually contain that section’s heading line
    if lawcode and sec:
        if not re.search(rf"\b{re.escape(sec)}\.", text):
            try:
                url2 = f"https://leginfo.legislature.ca.gov/faces/codes_displaySection.xhtml?lawCode={lawcode}&sectionNum={sec}"
                html2 = fetch_html(url2)
                text2 = extract_leginfo_text(html2, sec)
                if len(text2) > 100:
                    url, text = url2, text2
            except Exception:
                pass

    short = summarize_to_answer(q, text, sec)
    return {"answer": short, "citation": url}

def main():
    if len(sys.argv) < 2:
        print("Usage: python scripts/ask_cli.py \"Your question\"")
        sys.exit(2)
    q = " ".join(sys.argv[1:])
    out = ask(q)
    print(out["answer"])
    if out.get("citation"):
        print(f"\nSource: {out['citation']}")

if __name__ == "__main__":
    main()
