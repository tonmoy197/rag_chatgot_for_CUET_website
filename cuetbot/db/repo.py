from __future__ import annotations

import hashlib
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from cuetbot.config import get_settings


@dataclass(frozen=True)
class DocumentRow:
    id: int
    canonical_url: str
    source_type: str


@dataclass(frozen=True)
class DocumentVersionRow:
    id: int
    document_id: int
    content_hash: str
    raw_path: str


def connect() -> sqlite3.Connection:
    s = get_settings()
    conn = sqlite3.connect(str(s.cuetbot_sqlite_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def upsert_document(conn: sqlite3.Connection, canonical_url: str, source_type: str) -> DocumentRow:
    row = conn.execute("SELECT id, canonical_url, source_type FROM documents WHERE canonical_url=?;", (canonical_url,)).fetchone()
    if row:
        conn.execute(
            "UPDATE documents SET last_seen_at=datetime('now'), is_active=1, source_type=? WHERE id=?;",
            (source_type, row["id"]),
        )
        return DocumentRow(id=int(row["id"]), canonical_url=str(row["canonical_url"]), source_type=str(row["source_type"]))

    cur = conn.execute(
        "INSERT INTO documents(canonical_url, source_type) VALUES (?, ?);",
        (canonical_url, source_type),
    )
    return DocumentRow(id=int(cur.lastrowid), canonical_url=canonical_url, source_type=source_type)


def latest_version_hash(conn: sqlite3.Connection, document_id: int) -> str | None:
    row = conn.execute(
        "SELECT content_hash FROM document_versions WHERE document_id=? ORDER BY id DESC LIMIT 1;",
        (document_id,),
    ).fetchone()
    return str(row["content_hash"]) if row else None


def insert_version_if_changed(
    conn: sqlite3.Connection,
    document_id: int,
    *,
    content_hash: str,
    raw_path: Path,
    http_etag: str | None = None,
    http_last_modified: str | None = None,
    title: str | None = None,
    language: str | None = None,
) -> DocumentVersionRow | None:
    prev = latest_version_hash(conn, document_id)
    if prev == content_hash:
        return None

    conn.execute(
        "UPDATE document_versions SET is_superseded=1 WHERE document_id=?;",
        (document_id,),
    )

    cur = conn.execute(
        """
        INSERT INTO document_versions(
          document_id, http_etag, http_last_modified, content_hash, title, language, raw_path, parse_status, is_superseded
        ) VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', 0);
        """,
        (document_id, http_etag, http_last_modified, content_hash, title, language, str(raw_path)),
    )
    return DocumentVersionRow(id=int(cur.lastrowid), document_id=document_id, content_hash=content_hash, raw_path=str(raw_path))


def set_parse_status(conn: sqlite3.Connection, version_id: int, status: str) -> None:
    conn.execute("UPDATE document_versions SET parse_status=? WHERE id=?;", (status, version_id))


def insert_chunks(
    conn: sqlite3.Connection,
    version_id: int,
    chunks: Iterable[tuple[int, str, int, str | None, int | None]],
) -> list[int]:
    """
    chunks: (chunk_index, content_text, tokens_est, section_hint, page_number)
    Returns chunk_ids in the same order inserted.
    """
    chunk_ids: list[int] = []
    for chunk_index, content_text, tokens_est, section_hint, page_number in chunks:
        cur = conn.execute(
            """
            INSERT INTO chunks(document_version_id, chunk_index, content_text, content_tokens_est, section_hint, page_number)
            VALUES (?, ?, ?, ?, ?, ?);
            """,
            (version_id, chunk_index, content_text, tokens_est, section_hint, page_number),
        )
        cid = int(cur.lastrowid)
        chunk_ids.append(cid)
        conn.execute("INSERT INTO chunks_fts(rowid, content_text, chunk_id) VALUES (?, ?, ?);", (cid, content_text, cid))
    return chunk_ids


def fts_search(conn: sqlite3.Connection, query: str, limit: int = 10) -> list[int]:
    q = _fts_sanitize(query)
    if not q:
        return []
    try:
        rows = conn.execute(
            """
            SELECT chunk_id
            FROM chunks_fts
            WHERE chunks_fts MATCH ?
            LIMIT ?;
            """,
            (q, limit),
        ).fetchall()
        return [int(r["chunk_id"]) for r in rows]
    except sqlite3.OperationalError:
        # If user input still breaks FTS syntax, fail closed (no keyword hits).
        return []


def _fts_sanitize(user_query: str) -> str:
    """
    Build a safe FTS5 query:
    - remove punctuation/operators that can break MATCH syntax
    - quote tokens and AND them together
    """
    s = user_query.lower()
    # Replace common punctuation/operators with spaces
    s = re.sub(r"[\"'`~!@#$%^&*()=+{}\[\]|\\\\:;,.<>/?]+", " ", s)
    terms = [t for t in s.split() if len(t) >= 2]
    if not terms:
        return ""
    # Quote each term to avoid FTS operators and force token search
    return " AND ".join([f'"{t}"' for t in terms[:10]])


def get_chunk_texts(conn: sqlite3.Connection, chunk_ids: list[int]) -> list[sqlite3.Row]:
    if not chunk_ids:
        return []
    qmarks = ",".join(["?"] * len(chunk_ids))
    rows = conn.execute(
        f"""
        SELECT
          c.id as chunk_id,
          c.content_text,
          c.page_number,
          dv.fetched_at,
          dv.title,
          d.canonical_url
        FROM chunks c
        JOIN document_versions dv ON dv.id = c.document_version_id
        JOIN documents d ON d.id = dv.document_id
        WHERE c.id IN ({qmarks});
        """,
        tuple(chunk_ids),
    ).fetchall()
    by_id = {int(r["chunk_id"]): r for r in rows}
    return [by_id[cid] for cid in chunk_ids if cid in by_id]

