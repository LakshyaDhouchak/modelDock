"""Thread-safe SQLite persistence with private filesystem permissions."""

import json
import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from modeldock.core.errors import StorageError
from modeldock.core.models import Event, LogEntry, Workload, WorkloadStatus
from modeldock.core.permissions import secure_directory, secure_file
from modeldock.core.redact import redact
from modeldock.storage.migrations import migrate

WORKLOAD_LIMIT = 1000
LOG_LIMIT = 500
SAMPLE_LIMIT = 200_000
SAMPLE_COLUMNS = (
    "ts",
    "cpu",
    "ram_percent",
    "ram_used",
    "ram_total",
    "gpu_percent",
    "vram_used",
    "vram_total",
    "gpu_temp",
    "disk_percent",
)
FINISHED_WORKLOAD_DELETE = (
    "DELETE FROM workloads WHERE rowid IN "
    "(SELECT rowid FROM workloads "
    "WHERE json_extract(data, '$.status') IN ('completed', 'failed', 'cancelled') "
    "ORDER BY rowid DESC LIMIT -1 OFFSET ?)"
)


class Database:
    def __init__(self, data_dir: Path, event_retention: int) -> None:
        self._retention = event_retention
        self._lock = threading.Lock()
        self._data_dir = data_dir
        self.recovered_from: Path | None = None

        path = data_dir / "modeldock.db"

        try:
            secure_directory(data_dir)
        except OSError as exc:
            raise StorageError(f"Cannot open database {path}: {exc}") from exc

        try:
            self._conn = self._open(path)
        except sqlite3.OperationalError as exc:
            raise StorageError(f"Cannot open database {path}: {exc}") from exc
        except sqlite3.DatabaseError as exc:
            self._conn = self._recover(path, exc)
        except (OSError, StorageError) as exc:
            raise StorageError(f"Cannot open database {path}: {exc}") from exc

    @staticmethod
    def _secure_database_files(path: Path) -> None:
        """Secure the database and any SQLite sidecar files."""
        for suffix in ("", "-wal", "-shm"):
            candidate = path.with_name(path.name + suffix)
            if candidate.exists():
                secure_file(candidate)

    @staticmethod
    def _open(path: Path) -> sqlite3.Connection:
        conn: sqlite3.Connection | None = None

        try:
            path.touch(mode=0o600, exist_ok=True)
            secure_file(path)

            conn = sqlite3.connect(
                path,
                check_same_thread=False,
                timeout=10,
            )

            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.execute("PRAGMA busy_timeout=10000")

            if conn.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise sqlite3.DatabaseError("database failed its integrity check")

            migrate(conn, path)

            Database._secure_database_files(path)

        except BaseException:
            if conn is not None:
                conn.close()
            raise

        return conn

    def _recover(self, path: Path, cause: Exception) -> sqlite3.Connection:
        """Keep damaged database files for inspection and create a new database."""
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
        aside = path.with_name(f"{path.name}.corrupt-{stamp}")

        try:
            self._secure_database_files(path)

            for suffix in ("", "-wal", "-shm"):
                source = path.with_name(path.name + suffix)

                if source.exists():
                    destination = aside.with_name(aside.name + suffix)
                    source.replace(destination)
                    secure_file(destination)

            conn = self._open(path)

        except (OSError, sqlite3.Error, StorageError) as exc:
            raise StorageError(f"Cannot open or repair database {path}: {cause}") from exc

        self.recovered_from = aside
        return conn

    def _write(self, *statements: tuple[str, tuple[object, ...]]) -> int:
        try:
            with self._lock, self._conn:
                ids = [self._conn.execute(sql, args).lastrowid for sql, args in statements]
        except sqlite3.Error as exc:
            raise StorageError(str(exc)) from exc

        return ids[0] or 0

    def _read(self, sql: str, args: tuple[object, ...]) -> list[tuple[Any, ...]]:
        try:
            with self._lock:
                return self._conn.execute(sql, args).fetchall()
        except sqlite3.Error as exc:
            raise StorageError(str(exc)) from exc

    def set_event_retention(self, value: int) -> None:
        self._retention = value

    def ping(self) -> bool:
        try:
            self._read("SELECT 1", ())
        except StorageError:
            return False
        return True

    # events

    def add_event(self, type_: str, message: str) -> Event:
        now = datetime.now(timezone.utc)
        message = redact(message)

        row = self._write(
            (
                "INSERT INTO events (created_at, type, message) VALUES (?, ?, ?)",
                (now.isoformat(), type_, message),
            ),
            (
                "DELETE FROM events WHERE id <= (SELECT MAX(id) FROM events) - ?",
                (self._retention,),
            ),
        )

        return Event(
            id=row,
            created_at=now,
            type=type_,
            message=message,
        )

    def events(
        self,
        limit: int,
        after: int | None = None,
        type_: str | None = None,
    ) -> list[Event]:
        """Newest first, or oldest first when reading forward from `after`."""
        read_args: tuple[object, ...]
        if type_ is None:
            if after is None:
                sql = (
                    "SELECT id, created_at, type, message FROM events "
                    "WHERE id > ? ORDER BY id DESC LIMIT ?"
                )
            else:
                sql = (
                    "SELECT id, created_at, type, message FROM events "
                    "WHERE id > ? ORDER BY id ASC LIMIT ?"
                )
            read_args = (after or 0, limit)
        else:
            if after is None:
                sql = (
                    "SELECT id, created_at, type, message FROM events "
                    "WHERE id > ? AND type = ? ORDER BY id DESC LIMIT ?"
                )
            else:
                sql = (
                    "SELECT id, created_at, type, message FROM events "
                    "WHERE id > ? AND type = ? ORDER BY id ASC LIMIT ?"
                )
            read_args = (after or 0, type_, limit)

        rows = self._read(sql, read_args)

        keys = ("id", "created_at", "type", "message")
        return [Event.model_validate(dict(zip(keys, row, strict=True))) for row in rows]

    def events_since(
        self,
        since: datetime | None,
        types: tuple[str, ...],
        limit: int,
    ) -> list[Event]:
        """Events of the given types from `since`, oldest first."""
        if not types:
            return []

        args: list[object] = [json.dumps(types)]
        if since is not None:
            args.append(since.isoformat())
            sql = (
                "SELECT id, created_at, type, message FROM events "
                "WHERE type IN (SELECT value FROM json_each(?)) "
                "AND created_at >= ? ORDER BY id LIMIT ?"
            )
        else:
            sql = (
                "SELECT id, created_at, type, message FROM events "
                "WHERE type IN (SELECT value FROM json_each(?)) "
                "ORDER BY id LIMIT ?"
            )

        rows = self._read(sql, (*args, limit))

        keys = ("id", "created_at", "type", "message")
        return [Event.model_validate(dict(zip(keys, row, strict=True))) for row in rows]

    def last_event_id(self) -> int:
        return int(
            str(
                self._read(
                    "SELECT COALESCE(MAX(id), 0) FROM events",
                    (),
                )[0][0]
            )
        )

    # workloads

    def save_workload(self, workload: Workload) -> None:
        self._write(
            (
                "INSERT INTO workloads VALUES (?, ?) "
                "ON CONFLICT(id) DO UPDATE SET data = excluded.data",
                (
                    workload.id,
                    workload.model_dump_json(
                        exclude={
                            "pid",
                            "queue_seconds",
                            "controllable",
                            "duration_seconds",
                            "tokens_per_second",
                        }
                    ),
                ),
            ),
            (
                FINISHED_WORKLOAD_DELETE,
                (WORKLOAD_LIMIT,),
            ),
            (
                "DELETE FROM logs WHERE workload_id NOT IN (SELECT id FROM workloads)",
                (),
            ),
            (
                "DELETE FROM workload_samples WHERE workload_id NOT IN (SELECT id FROM workloads)",
                (),
            ),
        )

    def add_log(self, workload_id: str, level: str, message: str) -> None:
        self._write(
            (
                "INSERT INTO logs (workload_id, created_at, level, message) VALUES (?, ?, ?, ?)",
                (workload_id, datetime.now(timezone.utc).isoformat(), level, message),
            ),
            (
                "DELETE FROM logs WHERE workload_id = ? AND id NOT IN "
                "(SELECT id FROM logs WHERE workload_id = ? ORDER BY id DESC LIMIT ?)",
                (workload_id, workload_id, LOG_LIMIT),
            ),
        )

    def logs(self, workload_id: str) -> list[LogEntry]:
        rows = self._read(
            "SELECT created_at, level, message FROM logs WHERE workload_id = ? ORDER BY id",
            (workload_id,),
        )

        keys = ("created_at", "level", "message")
        return [LogEntry.model_validate(dict(zip(keys, row, strict=True))) for row in rows]

    def workload(self, id_: str) -> Workload | None:
        rows = self._read(
            "SELECT data FROM workloads WHERE id = ?",
            (id_,),
        )

        return Workload.model_validate_json(str(rows[0][0])) if rows else None

    def workloads(
        self,
        status: WorkloadStatus | None = None,
    ) -> list[Workload]:
        args: tuple[str, ...] = ()

        if status is not None:
            args = (status.value,)

        sql = (
            "SELECT data FROM workloads WHERE json_extract(data, '$.status') = ? ORDER BY rowid"
            if status is not None
            else "SELECT data FROM workloads ORDER BY rowid"
        )
        rows = self._read(sql, args)

        return [Workload.model_validate_json(str(row[0])) for row in rows]

    # resource history

    def add_sample(
        self,
        ts: float,
        values: dict[str, float | int | None],
    ) -> None:
        columns = SAMPLE_COLUMNS
        row = (ts, *(values.get(column) for column in columns[1:]))

        self._write(
            (
                "INSERT OR REPLACE INTO samples "
                "(ts, cpu, ram_percent, ram_used, ram_total, gpu_percent, "
                "vram_used, vram_total, gpu_temp, disk_percent) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                row,
            )
        )

    def add_workload_sample(
        self,
        workload_id: str,
        ts: float,
        cpu: float | None,
        rss: int | None,
        vram: int | None,
        gpu: float | None,
    ) -> None:
        self._write(
            (
                "INSERT INTO workload_samples (workload_id, ts, cpu, rss, vram, gpu) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (workload_id, ts, cpu, rss, vram, gpu),
            )
        )

    def workload_samples(
        self,
        workload_id: str,
        limit: int = 600,
    ) -> list[dict[str, Any]]:
        rows = self._read(
            "SELECT ts, cpu, rss, vram, gpu FROM workload_samples "
            "WHERE workload_id = ? ORDER BY ts DESC LIMIT ?",
            (workload_id, limit),
        )

        keys = ("ts", "cpu", "rss", "vram", "gpu")
        return [dict(zip(keys, row, strict=True)) for row in reversed(rows)]

    def samples(
        self,
        since: float,
        max_points: int = 240,
    ) -> list[dict[str, Any]]:
        """Samples from `since`, averaged into at most `max_points` buckets."""
        now = time.time()
        span = max(now - since, 1.0)
        bucket = max(span / max_points, 1.0)

        rows = self._read(
            "SELECT MIN(ts), AVG(cpu), AVG(ram_percent), AVG(ram_used), "
            "MAX(ram_total), AVG(gpu_percent), AVG(vram_used), MAX(vram_total), "
            "MAX(gpu_temp), AVG(disk_percent), MAX(ram_percent), "
            "MAX(vram_used), COUNT(*) FROM samples "
            "WHERE ts >= ? GROUP BY CAST((ts - ?) / ? AS INTEGER) ORDER BY 1",
            (since, since, bucket),
        )

        keys = (
            "ts",
            "cpu",
            "ram_percent",
            "ram_used",
            "ram_total",
            "gpu_percent",
            "vram_used",
            "vram_total",
            "gpu_temp",
            "disk_percent",
            "ram_percent_max",
            "vram_used_max",
            "n",
        )

        return [dict(zip(keys, row, strict=True)) for row in rows]

    def sample_peaks(self, since: float | None) -> dict[str, Any]:
        args = (since,) if since is not None else ()

        out: dict[str, Any] = {}

        peak_queries = {
            "ram_percent": (
                "SELECT ram_percent, ts FROM samples "
                "WHERE ts >= ? AND ram_percent IS NOT NULL "
                "ORDER BY ram_percent DESC LIMIT 1",
                "SELECT ram_percent, ts FROM samples "
                "WHERE ram_percent IS NOT NULL "
                "ORDER BY ram_percent DESC LIMIT 1",
            ),
            "vram_used": (
                "SELECT vram_used, ts FROM samples "
                "WHERE ts >= ? AND vram_used IS NOT NULL "
                "ORDER BY vram_used DESC LIMIT 1",
                "SELECT vram_used, ts FROM samples "
                "WHERE vram_used IS NOT NULL "
                "ORDER BY vram_used DESC LIMIT 1",
            ),
            "gpu_percent": (
                "SELECT gpu_percent, ts FROM samples "
                "WHERE ts >= ? AND gpu_percent IS NOT NULL "
                "ORDER BY gpu_percent DESC LIMIT 1",
                "SELECT gpu_percent, ts FROM samples "
                "WHERE gpu_percent IS NOT NULL "
                "ORDER BY gpu_percent DESC LIMIT 1",
            ),
            "cpu": (
                "SELECT cpu, ts FROM samples "
                "WHERE ts >= ? AND cpu IS NOT NULL "
                "ORDER BY cpu DESC LIMIT 1",
                "SELECT cpu, ts FROM samples WHERE cpu IS NOT NULL ORDER BY cpu DESC LIMIT 1",
            ),
        }

        for key, (sql_since, sql_all) in peak_queries.items():
            rows = self._read(
                sql_since if since is not None else sql_all,
                args if since is not None else (),
            )

            out[key] = (rows[0][0], rows[0][1]) if rows else None

        return out

    def first_sample_time(self) -> float | None:
        value = self._read("SELECT MIN(ts) FROM samples", ())[0][0]
        return None if value is None else float(value)

    def sample_count(self) -> int:
        return int(self._read("SELECT COUNT(*) FROM samples", ())[0][0])

    def prune_samples(self, older_than: float) -> None:
        self._write(
            ("DELETE FROM samples WHERE ts < ?", (older_than,)),
            (
                "DELETE FROM samples WHERE ts NOT IN "
                "(SELECT ts FROM samples ORDER BY ts DESC LIMIT ?)",
                (SAMPLE_LIMIT,),
            ),
            ("DELETE FROM workload_samples WHERE ts < ?", (older_than,)),
        )

    # explicit deletion requested by the user

    def purge(self, scope: str) -> int:
        """Delete stored data. Returns the number of rows removed."""
        statements = {
            "history": [
                "DELETE FROM samples",
                "DELETE FROM workload_samples",
            ],
            "events": [
                "DELETE FROM events",
            ],
            "content": [
                "DELETE FROM logs WHERE level = 'content'",
            ],
            "logs": [
                "DELETE FROM logs",
            ],
            "workloads": [
                "DELETE FROM workloads WHERE "
                "json_extract(data, '$.status') IN "
                "('completed', 'failed', 'cancelled')",
                "DELETE FROM logs WHERE workload_id NOT IN (SELECT id FROM workloads)",
                "DELETE FROM workload_samples WHERE workload_id NOT IN (SELECT id FROM workloads)",
            ],
        }

        if scope not in statements:
            raise StorageError(f"Unknown data scope: {scope}")

        try:
            with self._lock, self._conn:
                return sum(self._conn.execute(sql).rowcount for sql in statements[scope])
        except sqlite3.Error as exc:
            raise StorageError(str(exc)) from exc

    def close(self) -> None:
        with self._lock:
            self._conn.close()
            self._secure_database_files(self._data_dir / "modeldock.db")
