from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
import re, requests, warnings, os
from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning

router = APIRouter(prefix="/ask", tags=["ask"])

# Silence noisy leginfo parser warning
warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)

class AskIn(BaseModel):
    q: str
    limit: int | None = 5

class AskOut(BaseModel):
    answer: str
    citation: str | None = None

def fetch_html(url: str) -> str:
    r = requests.get(url, timeout=30)
    r.raise_for_status()
    return r.text

def _slice_at_section(raw_text: str, sec_num: str) -> str:
    patt_list = [
        rf"\b{re.escape(sec_num)}\.\s",     # e.g., "23152."
        rf"§\s*{re.escape(sec_num)}\b",     # e.g., "§ 23152"
    ]
    for patt in patt_list:
        m = re.search(patt, raw_text)
        if m:
            return raw_text[m.start():].strip()
    return raw_text.strip()

def extract_leginfo_text(html: str, sec_num: str | None) -> str:
    soup = BeautifulSoup(html, "lxml")

    selects = ["#content","#colcenter","div#section","div#codes_content","div#maincontent","article","pre","main"]
    blocks = [soup.select_one(s) for s in selects]
    blocks = [b for b in blocks if b and b.get_text(strip=True)]

    if not blocks:
        candidates = sorted(soup.find_all(["div","section","main","pre"]),
                            key=lambda d: len(d.get_text(strip=True)), reverse=True)
        text = (candidates[0].get_text(" ", strip=True) if candidates else soup.get_text(" ", strip=True))
    else:
        text = max(blocks, key=lambda n: len(n.get_text(" ", strip=True))).get_text(" ", strip=True)

    # strip boilerplate
    text = re.sub(r"skip to content.*?Favorites\s+", " ", text, flags=re.I)
    text = re.sub(r"Quick Search:.*?California Law\s*>>\s*>>\s*", " ", text, flags=re.I)
    text = re.sub(r"\s{2,}", " ", text).strip()

    if sec_num:
        text = _slice_at_section(text, sec_num)

    return text

def summarize_to_answer(q: str, text: str, sec_num: str | None) -> str:
    lines = [l.strip() for l in re.split(r"[\n]", text) if l.strip()]

    if sec_num:
        sec_pat = rf"^{re.escape(sec_num)}\."
        for i, l in enumerate(lines):
            if re.search(sec_pat, l):
                lines = lines[i:]
                break

    subs = [l for l in lines if re.match(r"^\(?[a-z0-9]\)", l)]
    picked = subs[:6] if subs else lines[:5]
    body = "\n".join(f"- {l}" for l in picked)
    return f"Question: {q}\nAnswer (extract):\n{body}"

def parse_code_and_section(q: str):
    m = re.search(r"\b([A-Z]{2,5})\s*([0-9]+(?:\.[0-9]+)?)\b", q)
    if m:
        return m.group(1), m.group(2)
    return None, None

@router.post("", response_model=AskOut)
def ask(payload: AskIn):
    q = payload.q.strip()
    if not q:
        raise HTTPException(status_code=400, detail="Empty question")

    lawcode, sec = parse_code_and_section(q)
    exact_url = None

    # 1) Direct exact-section fetch if query names one
    if lawcode and sec:
        exact_url = f"https://leginfo.legislature.ca.gov/faces/codes_displaySection.xhtml?lawCode={lawcode}&sectionNum={sec}"
        try:
            html = fetch_html(exact_url)
            text = extract_leginfo_text(html, sec)
            if len(text) > 100:
                short = summarize_to_answer(q, text, sec)
                return AskOut(answer=short, citation=exact_url)
        except Exception:
            exact_url = None  # fall through

    # 2) Fallback: hit internal /search on the SAME server by default
    try:
        API_BASE = os.getenv("API_BASE", "http://127.0.0.1:8000")  # LOCAL BY DEFAULT
        ADMIN_TOKEN = os.getenv("ADMIN_TOKEN", "laiyer123")
        hdrs = {"Content-Type":"application/json","X-Admin-Token":ADMIN_TOKEN}

        r = requests.post(f"{API_BASE}/search", headers=hdrs,
                          json={"q": q, "limit": payload.limit or 5}, timeout=30)
        r.raise_for_status()
        data = r.json()
        matches = data.get("matches", []) or data.get("results", []) or []
        if not matches:
            raise HTTPException(status_code=404, detail="No matches")

        # de-dupe by source_id/url
        seen, top = set(), None
        for m in matches:
            key = m.get("source_id") or m.get("url")
            if key and key not in seen:
                seen.add(key); top = m; break
        if not top:
            raise HTTPException(status_code=404, detail="No matches")

        url = top.get("url") or top.get("source_id")
        html = fetch_html(url)
        text = extract_leginfo_text(html, sec)

        # self-correct once if a section was named but not found in body
        if lawcode and sec and not re.search(rf"\b{re.escape(sec)}\.", text):
            try:
                url2 = f"https://leginfo.legislature.ca.gov/faces/codes_displaySection.xhtml?lawCode={lawcode}&sectionNum={sec}"
                html2 = fetch_html(url2)
                text2 = extract_leginfo_text(html2, sec)
                if len(text2) > 100:
                    url, text = url2, text2
            except Exception:
                pass

        short = summarize_to_answer(q, text, sec)
        return AskOut(answer=short, citation=url)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"ask failed: {type(e).__name__}: {e}")
