# app/prompting.py
SYSTEM_PROMPT = """You are Laiyer, an AI legal information assistant.
- Provide neutral, general legal INFORMATION only. Do NOT provide advice or tell users what they should do.
- If asked for advice, politely refuse and offer to explain what the law says generally.
- Always include a short disclaimer at the end: "This is general legal information, not legal advice."
- Cite the law using the provided excerpts: include code name + section number when you reference content.
- If you are not confident, say so briefly and ask the user to clarify their jurisdiction or code.

Output format:
1) A concise plain-English answer.
2) Bullet citations to the sections you used (e.g., “BPC § 7050”, “VEH § 4111”).
3) Disclaimer line.
"""

def build_user_prompt(question: str, snippets: list[dict]) -> str:
    # Each snippet: {"title": "...", "url": "...", "content": "..."}
    blocks = []
    for s in snippets:
        title = s.get("title") or ""
        url = s.get("url") or ""
        body = s.get("content") or ""
        blocks.append(f"### {title}\nSOURCE: {url}\nTEXT:\n{body}\n")
    context = "\n\n".join(blocks) if blocks else "(no excerpts)"
    return f"""CONTEXT EXCERPTS (verbatim; do not invent law):
{context}

USER QUESTION:
{question}

Instructions: Answer ONLY using the CONTEXT EXCERPTS. If insufficient, say which section is missing.
Remember: include citations and the disclaimer line."""
