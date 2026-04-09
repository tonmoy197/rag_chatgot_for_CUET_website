from __future__ import annotations

import re


def estimate_tokens(text: str) -> int:
    # cheap heuristic: ~4 chars/token in English-ish text
    return max(1, len(text) // 4)


def chunk_text(text: str, *, max_chars: int = 6000, min_chars: int = 800) -> list[str]:
    """
    Paragraph-based chunking (fast, simple, good enough to start).
    """
    cleaned = re.sub(r"\n{3,}", "\n\n", text).strip()
    if not cleaned:
        return []

    paras = [p.strip() for p in cleaned.split("\n\n") if p.strip()]
    chunks: list[str] = []
    buf: list[str] = []
    size = 0
    for p in paras:
        if size + len(p) + 2 > max_chars and size >= min_chars:
            chunks.append("\n\n".join(buf).strip())
            buf = [p]
            size = len(p)
        else:
            buf.append(p)
            size += len(p) + 2
    if buf:
        chunks.append("\n\n".join(buf).strip())
    return chunks

