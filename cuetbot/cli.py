from __future__ import annotations

import typer
from rich import print

from cuetbot.api.server import run_dev_server
from cuetbot.db.commands import db_app
from cuetbot.embed.commands import embed_app
from cuetbot.ingest.commands import ingest_app
from cuetbot.pipeline import RunAllParams, run_all

app = typer.Typer(add_completion=False, help="CUET website RAG chatbot (local-first).")
app.add_typer(db_app, name="db")
app.add_typer(ingest_app, name="ingest")
app.add_typer(embed_app, name="embed")


@app.command("run-all")
def run_all_cmd(
    seed: str = "https://cuet.ac.bd/",
    max_pages: int = 300,
    delay_s: float = 0.2,
    limit_versions: int = 80,
    serve: bool = False,
    host: str = "127.0.0.1",
    port: int = 8000,
) -> None:
    """One-click: db init -> ingest -> embed (optionally serve)."""
    run_all(RunAllParams(seed=seed, max_pages=max_pages, delay_s=delay_s, limit_versions=limit_versions))
    if serve:
        print(f"[bold]Starting server[/bold] at http://{host}:{port}")
        run_dev_server(host=host, port=port, reload=True)


@app.command()
def serve(host: str = "127.0.0.1", port: int = 8000, reload: bool = True) -> None:
    """Run the local API + UI server."""
    print(f"[bold]Starting server[/bold] at http://{host}:{port}")
    run_dev_server(host=host, port=port, reload=reload)


if __name__ == "__main__":
    app()

