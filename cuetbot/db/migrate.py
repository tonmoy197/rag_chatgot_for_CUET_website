from __future__ import annotations

import sqlite3
from pathlib import Path

from cuetbot.config import get_settings


def _migrations_dir() -> Path:
    return Path(__file__).resolve().parents[2] / "migrations"


def _ensure_schema_migrations_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          filename TEXT NOT NULL UNIQUE,
          applied_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        """
    )


def init_db() -> None:
    s = get_settings()
    conn = sqlite3.connect(str(s.cuetbot_sqlite_path))
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        _ensure_schema_migrations_table(conn)

        mig_dir = _migrations_dir()
        mig_dir.mkdir(parents=True, exist_ok=True)
        migration_files = sorted([p for p in mig_dir.glob("*.sql")])

        applied = {row[0] for row in conn.execute("SELECT filename FROM schema_migrations;").fetchall()}
        for path in migration_files:
            if path.name in applied:
                continue
            sql = path.read_text(encoding="utf-8")
            conn.executescript(sql)
            conn.execute("INSERT INTO schema_migrations(filename) VALUES (?);", (path.name,))
            conn.commit()
    finally:
        conn.close()

