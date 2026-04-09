from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RunAllParams:
    seed: str
    max_pages: int
    delay_s: float
    limit_versions: int


def run_all(p: RunAllParams) -> None:
    from cuetbot.db.migrate import init_db
    from cuetbot.ingest.commands import run as ingest_run
    from cuetbot.embed.commands import run as embed_run

    init_db()
    ingest_run(seed=p.seed, max_pages=p.max_pages, delay_s=p.delay_s)
    embed_run(limit_versions=p.limit_versions)

