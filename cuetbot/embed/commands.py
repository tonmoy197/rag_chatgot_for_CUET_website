from __future__ import annotations

import sqlite3
from pathlib import Path

import typer
from rich import print

from cuetbot.config import get_settings
from cuetbot.db.migrate import init_db
from cuetbot.db.repo import connect
from cuetbot.embed.chunking import chunk_text, estimate_tokens
from cuetbot.embed.faiss_index import add_vectors, load_or_create, save
from cuetbot.embed.openai_embed import embed_texts
from cuetbot.ingest.parsers import parse_html, parse_pdf


embed_app = typer.Typer(add_completion=False, help="Chunk, embed, and build/search FAISS index.")


def _unembedded_versions(conn: sqlite3.Connection, limit: int) -> list[sqlite3.Row]:
    return conn.execute(
        """
        SELECT dv.id as version_id, d.canonical_url, d.source_type, dv.raw_path
        FROM document_versions dv
        JOIN documents d ON d.id = dv.document_id
        WHERE dv.parse_status IN ('pending','ok')
          AND NOT EXISTS (
            SELECT 1 FROM chunks c
            JOIN embeddings e ON e.chunk_id = c.id
            WHERE c.document_version_id = dv.id
          )
        ORDER BY dv.id ASC
        LIMIT ?;
        """,
        (limit,),
    ).fetchall()


@embed_app.command("run")
def run(limit_versions: int = 50) -> None:
    """
    Parse raw docs into chunks and embed new chunks into FAISS.
    (Initial implementation: parses per version; later we can parallelize.)
    """
    init_db()
    s = get_settings()
    conn = connect()
    try:
        versions = _unembedded_versions(conn, limit=limit_versions)
        if not versions:
            print("[yellow]No new versions to embed.[/yellow]")
            return

        # Determine embedding dimension from a single call (cheap, stable).
        test_vec = embed_texts(["dimension probe"]).vectors
        dim = int(test_vec.shape[1])
        fi = load_or_create(s.cuetbot_faiss_index_path, dim=dim)

        embedded_chunks = 0
        for v in versions:
            version_id = int(v["version_id"])
            url = str(v["canonical_url"])
            st = str(v["source_type"])
            raw_path = Path(str(v["raw_path"]))
            raw = raw_path.read_bytes()

            if st == "pdf":
                parsed = parse_pdf(raw)
                text = parsed.text
            else:
                parsed = parse_html(url, raw)
                text = parsed.text

            chunks = chunk_text(text)
            if not chunks:
                conn.execute("UPDATE document_versions SET parse_status='failed' WHERE id=?;", (version_id,))
                conn.commit()
                continue

            # Insert chunks
            chunk_ids: list[int] = []
            for i, ch in enumerate(chunks):
                cur = conn.execute(
                    """
                    INSERT INTO chunks(document_version_id, chunk_index, content_text, content_tokens_est, section_hint, page_number)
                    VALUES (?, ?, ?, ?, NULL, NULL);
                    """,
                    (version_id, i, ch, estimate_tokens(ch)),
                )
                cid = int(cur.lastrowid)
                chunk_ids.append(cid)
                conn.execute("INSERT INTO chunks_fts(rowid, content_text, chunk_id) VALUES (?, ?, ?);", (cid, ch, cid))
            conn.execute("UPDATE document_versions SET parse_status='ok' WHERE id=?;", (version_id,))
            conn.commit()

            # Embed in batches (small to fit RAM)
            batch_size = 32
            for b in range(0, len(chunks), batch_size):
                texts = chunks[b : b + batch_size]
                vecs = embed_texts(texts).vectors
                faiss_ids = add_vectors(fi, vecs)
                for local_idx, faiss_id in enumerate(faiss_ids):
                    cid = chunk_ids[b + local_idx]
                    conn.execute(
                        "INSERT OR REPLACE INTO embeddings(chunk_id, embedding_model, faiss_id) VALUES (?, ?, ?);",
                        (cid, s.openai_embed_model, int(faiss_id)),
                    )
                conn.commit()
                embedded_chunks += len(texts)

        save(s.cuetbot_faiss_index_path, fi)
        print(f"[green]Embedded chunks[/green]: {embedded_chunks}")
    finally:
        conn.close()

