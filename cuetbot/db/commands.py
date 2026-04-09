from __future__ import annotations

import typer
from rich import print

from cuetbot.db.migrate import init_db

db_app = typer.Typer(add_completion=False, help="Database commands.")


@db_app.command("init")
def init() -> None:
    """Create database and apply migrations."""
    init_db()
    print("[green]Database initialized.[/green]")


@db_app.command("status")
def status() -> None:
    """Show quick DB stats."""
    from cuetbot.db.repo import connect

    conn = connect()
    try:
        doc = conn.execute("SELECT COUNT(*) as n FROM documents;").fetchone()["n"]
        ver = conn.execute("SELECT COUNT(*) as n FROM document_versions;").fetchone()["n"]
        ch = conn.execute("SELECT COUNT(*) as n FROM chunks;").fetchone()["n"]
        emb = conn.execute("SELECT COUNT(*) as n FROM embeddings;").fetchone()["n"]
    finally:
        conn.close()
    print(f"[bold]documents[/bold]: {doc}")
    print(f"[bold]versions[/bold]: {ver}")
    print(f"[bold]chunks[/bold]: {ch}")
    print(f"[bold]embeddings[/bold]: {emb}")

