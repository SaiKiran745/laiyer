# utils/scrape.py
from __future__ import annotations
import re
import httpx
from bs4 import BeautifulSoup

USER_AGENT = "Mozilla/5.0 (compatible; LaiyerRAG/0.3; +https://example.local)"

def _clean_text(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    return text

def _extract_cornell_lii(soup: BeautifulSoup) -> tuple[str, str] | None:
    """
    Cornell LII (law.cornell.edu) specific extraction.
    We prefer only the statute content, not the navigation, toolbox, etc.
    """
    # Title
    title_tag = soup.select_one("h1")
    title = _clean_text(title_tag.get_text(" ")) if title_tag else None

    # Main text block: the statute body often lives within #text or .section
    # (LII evolves; we try several reasonable containers)
    candidates = [
        "#text",               # common id for content region
        "div.section",         # statute section content
        "article",             # generic article container
        "main",                # main region fallback
    ]
    body = ""
    for sel in candidates:
        el = soup.select_one(sel)
        if el:
            # Remove obvious chrome/toolbox areas inside the candidate
            for bad in el.select("nav, header, footer, form, .toolbox, .usctoolbox, .nav, .breadcrumbs, .toolbar"):
                bad.decompose()
            body = el.get_text(" ")
            body = _clean_text(body)
            if len(body) > 200:
                break

    if not body:
        return None
    return (title or "Cornell LII Page", body)

def _generic_extract(soup: BeautifulSoup) -> tuple[str, str] | None:
    # Title
    title_tag = soup.find("title")
    title = _clean_text(title_tag.get_text(" ")) if title_tag else "Untitled"

    # Prefer <article>, then <main>, then all paragraphs
    for sel in ["article", "main"]:
        el = soup.select_one(sel)
        if el:
            txt = _clean_text(el.get_text(" "))
            if len(txt) > 200:
                return (title, txt)

    paras = soup.find_all("p")
    txt = _clean_text(" ".join(p.get_text(" ") for p in paras))
    if len(txt) > 200:
        return (title, txt)
    return None

def fetch_and_extract_text(url: str) -> tuple[str, str]:
    headers = {"User-Agent": USER_AGENT}
    with httpx.Client(timeout=30, headers=headers, follow_redirects=True) as client:
        resp = client.get(url)
        resp.raise_for_status()
        html = resp.text

    soup = BeautifulSoup(html, "lxml")

    if "law.cornell.edu" in url:
        out = _extract_cornell_lii(soup)
        if out:
            return out

    out = _generic_extract(soup)
    if out:
        return out

    # Worst-case fallback: whole-page text
    title = _clean_text(soup.title.get_text(" ")) if soup.title else "Untitled"
    body = _clean_text(soup.get_text(" "))
    return (title, body)
