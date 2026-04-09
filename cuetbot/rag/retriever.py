from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import numpy as np

from cuetbot.config import get_settings
from cuetbot.db.repo import connect, fts_search, get_chunk_texts
from cuetbot.embed.faiss_index import load_or_create, search
from cuetbot.embed.openai_embed import embed_texts


@dataclass(frozen=True)
class Source:
    url: str
    title: str
    page_number: int | None
    fetched_at: str


@dataclass(frozen=True)
class RetrievalResult:
    chunk_rows: list[dict]
    sources: list[Source]


def _faiss_id_to_chunk_id(conn, faiss_ids: list[int]) -> list[int]:
    if not faiss_ids:
        return []
    qmarks = ",".join(["?"] * len(faiss_ids))
    rows = conn.execute(
        f"SELECT chunk_id, faiss_id FROM embeddings WHERE faiss_id IN ({qmarks});",
        tuple(faiss_ids),
    ).fetchall()
    by_faiss = {int(r["faiss_id"]): int(r["chunk_id"]) for r in rows}
    return [by_faiss[fid] for fid in faiss_ids if fid in by_faiss]


def retrieve(question: str, *, top_k: int = 8) -> RetrievalResult:
    s = get_settings()
    conn = connect()
    try:
        # Vector retrieval
        qvec = embed_texts([question]).vectors[0]
        fi = load_or_create(s.cuetbot_faiss_index_path, dim=int(qvec.shape[0]))
        faiss_ids, _scores = search(fi, qvec, top_k=top_k)
        vec_chunk_ids = _faiss_id_to_chunk_id(conn, faiss_ids)

        # Keyword retrieval (FTS5)
        fts_chunk_ids = fts_search(conn, question, limit=top_k)

        # Merge (preserve order; de-dupe)
        merged: list[int] = []
        seen: set[int] = set()
        for cid in vec_chunk_ids + fts_chunk_ids:
            if cid not in seen:
                merged.append(cid)
                seen.add(cid)
            if len(merged) >= top_k:
                break

        rows = get_chunk_texts(conn, merged)
        chunk_rows = []
        sources: list[Source] = []
        seen_src: set[tuple[str, int | None]] = set()
        for r in rows:
            chunk_rows.append(
                {
                    "chunk_id": int(r["chunk_id"]),
                    "content_text": str(r["content_text"]),
                    "page_number": (int(r["page_number"]) if r["page_number"] is not None else None),
                    "fetched_at": str(r["fetched_at"]),
                    "title": (str(r["title"]) if r["title"] else str(r["canonical_url"])),
                    "url": str(r["canonical_url"]),
                }
            )
            key = (str(r["canonical_url"]), int(r["page_number"]) if r["page_number"] is not None else None)
            if key not in seen_src:
                seen_src.add(key)
                sources.append(
                    Source(
                        url=str(r["canonical_url"]),
                        title=(str(r["title"]) if r["title"] else str(r["canonical_url"])),
                        page_number=(int(r["page_number"]) if r["page_number"] is not None else None),
                        fetched_at=str(r["fetched_at"]),
                    )
                )

        return RetrievalResult(chunk_rows=chunk_rows, sources=sources)
    finally:
        conn.close()

