"""Ordered schema migrations. Never edit a released step; append a new one."""

import sqlite3
from pathlib import Path

from modeldock.core.errors import StorageError

MIGRATIONS: tuple[tuple[str, ...], ...] = (
    (
        "CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, "
        "created_at TEXT NOT NULL, type TEXT NOT NULL, message TEXT NOT NULL)",
    ),
    (
        "CREATE TABLE IF NOT EXISTS workloads (id TEXT PRIMARY KEY, data TEXT NOT NULL)",
        "CREATE TABLE IF NOT EXISTS logs (id INTEGER PRIMARY KEY AUTOINCREMENT, "
        "workload_id TEXT NOT NULL, created_at TEXT NOT NULL, level TEXT NOT NULL, "
        "message TEXT NOT NULL)",
        "CREATE INDEX IF NOT EXISTS logs_workload ON logs (workload_id)",
    ),
    ("CREATE INDEX IF NOT EXISTS events_type ON events (type, id)",),
    (
        "CREATE TABLE IF NOT EXISTS samples (ts REAL PRIMARY KEY, cpu REAL, ram_percent REAL, "
        "ram_used INTEGER, ram_total INTEGER, gpu_percent REAL, vram_used INTEGER, "
        "vram_total INTEGER, gpu_temp REAL, disk_percent REAL)",
        "CREATE TABLE IF NOT EXISTS workload_samples (workload_id TEXT NOT NULL, ts REAL NOT NULL, "
        "cpu REAL, rss INTEGER, vram INTEGER, gpu REAL)",
        "CREATE INDEX IF NOT EXISTS workload_samples_id ON workload_samples (workload_id, ts)",
    ),
)
SCHEMA_VERSION = len(MIGRATIONS)


def _version(conn: sqlite3.Connection) -> int:
    return int(conn.execute("PRAGMA user_version").fetchone()[0])


def migrate(conn: sqlite3.Connection, path: Path) -> None:
    """Upgrade in one transaction, backing up an existing database first."""
    version = _version(conn)
    if version > SCHEMA_VERSION:
        raise StorageError(f"{path} was created by a newer ModelDock")
    if version == SCHEMA_VERSION:
        return
    if version:
        backup = path.with_name(f"{path.name}.v{version}.bak")
        backup.touch(mode=0o600)
        target = sqlite3.connect(backup)
        try:
            conn.backup(target)
        finally:
            target.close()
    with conn:  # commits, or rolls everything back
        conn.execute("BEGIN IMMEDIATE")
        # Read again under the write lock: another process may have upgraded.
        for step in MIGRATIONS[_version(conn) :]:
            for statement in step:
                conn.execute(statement)
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
