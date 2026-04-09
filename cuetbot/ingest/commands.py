from __future__ import annotations

import asyncio
import sqlite3

import typer
from rich import print

ingest_app = typer.Typer(add_completion=False, help="Ingestion commands (crawler/parsers).")


@ingest_app.command("run")
def run(
    seed: str = "https://cuet.ac.bd/",
    max_pages: int = 1000,
    delay_s: float = 0.2,
) -> None:
    """Crawl allowed hosts and store raw versioned content (priority-first)."""
    from cuetbot.config import get_settings
    from cuetbot.db.migrate import init_db
    from cuetbot.db.repo import connect, insert_version_if_changed, sha256_bytes, upsert_document
    from cuetbot.ingest.crawler import canonicalize_url, crawl_iter, default_prioritizer
    from cuetbot.ingest.storage import raw_path_for_url, source_type_from_content_type

    init_db()
    s = get_settings()
    allowed_hosts = s.allowed_hosts_set()

    seed_url = canonicalize_url(seed)
    if seed_url.split("://", 1)[-1].split("/", 1)[0].lower() not in allowed_hosts:
        print(f"[red]Seed host not in allowlist.[/red] allowed={sorted(allowed_hosts)} seed={seed_url}")
        raise typer.Exit(code=2)

    conn = connect()
    try:
        cur = conn.execute("INSERT INTO crawl_runs(seed_url, status) VALUES (?, 'running');", (seed_url,))
        crawl_run_id = int(cur.lastrowid)
        conn.commit()

        stored = 0
        changed = 0

        async def _run() -> None:
            nonlocal stored, changed
            async for r in crawl_iter(
                seed_urls=[seed_url],
                allowed_hosts=allowed_hosts,
                max_pages=max_pages,
                delay_s=delay_s,
                user_agent=s.cuetbot_user_agent,
                prioritizer=default_prioritizer,
            ):
                canonical_url = canonicalize_url(r.final_url)
                st = source_type_from_content_type(r.content_type)
                doc = upsert_document(conn, canonical_url, st)

                h = sha256_bytes(r.content)
                raw_path = raw_path_for_url(canonical_url, h)
                if not raw_path.exists():
                    raw_path.write_bytes(r.content)

                ver = insert_version_if_changed(
                    conn,
                    doc.id,
                    content_hash=h,
                    raw_path=raw_path,
                    http_etag=r.etag,
                    http_last_modified=r.last_modified,
                    title=None,
                    language=None,
                )
                stored += 1
                if ver is not None:
                    changed += 1
                    conn.execute(
                        "INSERT INTO crawl_events(crawl_run_id, url, event_type, detail) VALUES (?, ?, 'changed', ?);",
                        (crawl_run_id, canonical_url, f"type={r.content_type}"),
                    )
                else:
                    conn.execute(
                        "INSERT INTO crawl_events(crawl_run_id, url, event_type, detail) VALUES (?, ?, 'fetched', ?);",
                        (crawl_run_id, canonical_url, f"type={r.content_type} unchanged"),
                    )
                conn.commit()

        asyncio.run(_run())

        conn.execute("UPDATE crawl_runs SET finished_at=datetime('now'), status='ok' WHERE id=?;", (crawl_run_id,))
        conn.commit()
    except Exception as e:
        conn.execute("UPDATE crawl_runs SET finished_at=datetime('now'), status='failed' WHERE id=?;", (crawl_run_id,))
        conn.commit()
        print(f"[red]Ingest failed[/red]: {e}")
        raise
    finally:
        conn.close()

    print(f"[green]Crawl complete[/green]. fetched={stored} changed_or_new_versions={changed} max_pages={max_pages}")


@ingest_app.command("update")
def update(seed: str = "https://cuet.ac.bd/", max_pages: int = 200, delay_s: float = 0.2) -> None:
    """
    Incremental update.
    Current implementation uses content hashing + versioning, so re-crawling is safe:
    unchanged pages won't create new versions (no re-embed needed later).
    """
    run(seed=seed, max_pages=max_pages, delay_s=delay_s)

