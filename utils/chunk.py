def chunk_text(
    text: str,
    chunk_size: int = 1200,
    chunk_overlap: int = 200,
) -> list[str]:
    """
    Overlapping, whitespace-aware chunking for long legal texts.
    """
    text = " ".join(text.split())  # collapse whitespace
    if len(text) <= chunk_size:
        return [text]

    chunks = []
    start = 0
    while start < len(text):
        end = min(len(text), start + chunk_size)
        # try to end on a sentence boundary
        cut = end
        for sep in [". ", "; ", ": ", "\n "]:
            pos = text.rfind(sep, start, end)
            if pos != -1 and pos > start + 200:  # avoid micro-chunks
                cut = pos + len(sep.strip())
                break
        chunks.append(text[start:cut].strip())
        if cut == len(text):
            break
        start = max(cut - chunk_overlap, 0)
    return [c for c in chunks if c]
