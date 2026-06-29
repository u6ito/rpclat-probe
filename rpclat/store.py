"""SQLite persistence for probe runs."""

from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    endpoint TEXT NOT NULL,
    url TEXT NOT NULL,
    samples INTEGER NOT NULL,
    ok INTEGER NOT NULL,
    p50_ms REAL,
    p95_ms REAL,
    block INTEGER,
    error TEXT,
    PRIMARY KEY (run_id, endpoint)
);
CREATE INDEX IF NOT EXISTS idx_runs_endpoint ON runs (endpoint, created_at);
"""


def connect(path) -> sqlite3.Connection:
    """Open the database, creating parent directories when needed."""
    target = Path(path)
    parent = str(target.parent)
    if parent not in ("", "."):
        target.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(target))
    connection.row_factory = sqlite3.Row
    return connection


def init_db(connection) -> None:
    connection.executescript(SCHEMA)
    connection.commit()


def record_sample(connection, run_id, created_at, sample) -> None:
    """Insert one endpoint result for a run, replacing an earlier duplicate."""
    connection.execute(
        "INSERT OR REPLACE INTO runs "
        "(run_id, created_at, endpoint, url, samples, ok, p50_ms, p95_ms, block, error) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            run_id,
            created_at,
            sample.endpoint,
            sample.url,
            len(sample.latencies),
            int(sample.ok),
            sample.p50(),
            sample.p95(),
            sample.block,
            sample.error,
        ),
    )
    connection.commit()


def endpoint_history(connection, endpoint, limit=5) -> list:
    """Most recent stored results for one endpoint name."""
    rows = connection.execute(
        "SELECT run_id, created_at, p50_ms, p95_ms, block FROM runs "
        "WHERE endpoint = ? ORDER BY created_at DESC LIMIT ?",
        (endpoint, limit),
    ).fetchall()
    return [dict(row) for row in rows]
