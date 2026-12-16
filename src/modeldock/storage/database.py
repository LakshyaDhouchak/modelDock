"""Thread-safe SQLite persistence."""

import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from modeldock.core.errors import StorageError
from modeldock.core.models import Event, LogEntry, Workload, WorkloadStatus
from modeldock.core.redact import redact
from modeldock.storage.migrations import migrate

WORKLOAD_LIMIT = 1000
LOG_LIMIT = 500
SAMPLE_LIMIT = 200_000  # hard cap on stored resource samples whatever the retention days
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
FINISHED = "json_extract(data, '$.status') IN ('completed', 'failed', 'cancelled')"


class Database:
    def __init__(self, data_dir: Path, event_retention: int) -> None:
        self._retention = event_retention
        self._lock = threading.Lock()
        self.recovered_from: Path | None = None  # set when a damaged file was set aside
        path = data_dir / "modeldock.db"
        try:
            data_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
            if _is_posix():
                data_dir.chmod(0o700)
        except OSError as exc:
            raise StorageError(f"Cannot open database {path}: {exc}") from exc
        try:
            self._conn = self._open(path)
        except sqlite3.OperationalError as exc:  # locked or unreadable; the file is not at fault
            raise StorageError(f"Cannot open database {path}: {exc}") from exc
        except sqlite3.DatabaseError as exc:  # not a database, malformed, failed integrity check
            self._conn = self._recover(path, exc)
        except (OSError, StorageError) as exc:
            raise StorageError(f"Cannot open database {path}: {exc}") from exc

    @staticmethod
    def _open(path: Path) -> sqlite3.Connection:
        conn: sqlite3.Connection | None = None
        try:
            path.touch(mode=0o600, exist_ok=True)
            conn = sqlite3.connect(path, check_same_thread=False, timeout=10)
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.execute("PRAGMA busy_timeout=10000")
            if conn.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise sqlite3.DatabaseError("database failed its integrity check")
            migrate(conn, path)
        except BaseException:
            if conn is not None:
                conn.close()
            raise
        return conn

    def _recover(self, path: Path, cause: Exception) -> sqlite3.Connection:
        """Keep a damaged file for inspection and start with an empty database."""
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
        aside = path.with_name(f"{path.name}.corrupt-{stamp}")
        try:
            for suffix in ("", "-wal", "-shm"):
                source = path.with_name(path.name + suffix)
                if source.exists():
                    source.replace(aside.with_name(aside.name + suffix))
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
        return Event(id=row, created_at=now, type=type_, message=message)

    def events(self, limit: int, after: int | None = None, type_: str | None = None) -> list[Event]:
        """Newest first, or oldest first when reading forward from `after`."""
        where, args = ["id > ?"], [after or 0]
        if type_ is not None:
            where.append("type = ?")
        order = "DESC" if after is None else "ASC"
        rows = self._read(
            "SELECT id, created_at, type, message FROM events "  # noqa: S608
            f"WHERE {' AND '.join(where)} ORDER BY id {order} LIMIT ?",
            (*args, *([] if type_ is None else [type_]), limit),
        )
        keys = ("id", "created_at", "type", "message")
        return [Event.model_validate(dict(zip(keys, r, strict=True))) for r in rows]

    def events_since(
        self, since: datetime | None, types: tuple[str, ...], limit: int
    ) -> list[Event]:
        """Events of the given types from `since`, oldest first."""
        marks = ",".join("?" * len(types))
        args: list[object] = [*types]
        where = f"type IN ({marks})"
        if since is not None:
            where += " AND created_at >= ?"
            args.append(since.isoformat())
        rows = self._read(
            "SELECT id, created_at, type, message FROM events "  # noqa: S608
            f"WHERE {where} ORDER BY id LIMIT ?",
            (*args, limit),
        )
        keys = ("id", "created_at", "type", "message")
        return [Event.model_validate(dict(zip(keys, r, strict=True))) for r in rows]

    def last_event_id(self) -> int:
        return int(str(self._read("SELECT COALESCE(MAX(id), 0) FROM events", ())[0][0]))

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
                f"DELETE FROM workloads WHERE rowid IN (SELECT rowid FROM workloads "  # noqa: S608
                f"WHERE {FINISHED} ORDER BY rowid DESC LIMIT -1 OFFSET ?)",
                (WORKLOAD_LIMIT,),
            ),
            ("DELETE FROM logs WHERE workload_id NOT IN (SELECT id FROM workloads)", ()),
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
        return [LogEntry.model_validate(dict(zip(keys, r, strict=True))) for r in rows]

    def workload(self, id_: str) -> Workload | None:
        rows = self._read("SELECT data FROM workloads WHERE id = ?", (id_,))
        return Workload.model_validate_json(str(rows[0][0])) if rows else None

    def workloads(self, status: WorkloadStatus | None = None) -> list[Workload]:
        where: str = ""
        args: tuple[str, ...] = ()
        if status is not None:
            where, args = "WHERE json_extract(data, '$.status') = ? ", (status.value,)
        rows = self._read(f"SELECT data FROM workloads {where}ORDER BY rowid", args)  # noqa: S608
        return [Workload.model_validate_json(str(r[0])) for r in rows]

    # resource history

    def add_sample(self, ts: float, values: dict[str, float | int | None]) -> None:
        columns = SAMPLE_COLUMNS
        row = (ts, *(values.get(c) for c in columns[1:]))
        self._write(
            (
                f"INSERT OR REPLACE INTO samples ({', '.join(columns)}) "  # noqa: S608
                f"VALUES ({', '.join('?' * len(columns))})",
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

    def workload_samples(self, workload_id: str, limit: int = 600) -> list[dict[str, Any]]:
        rows = self._read(
            "SELECT ts, cpu, rss, vram, gpu FROM workload_samples WHERE workload_id = ? "
            "ORDER BY ts DESC LIMIT ?",
            (workload_id, limit),
        )
        keys = ("ts", "cpu", "rss", "vram", "gpu")
        return [dict(zip(keys, r, strict=True)) for r in reversed(rows)]

    def samples(self, since: float, max_points: int = 240) -> list[dict[str, Any]]:
        """Samples from `since`, averaged into at most `max_points` buckets (maxima for peaks)."""
        now = time.time()
        span = max(now - since, 1.0)
        bucket = max(span / max_points, 1.0)
        rows = self._read(
            "SELECT MIN(ts), AVG(cpu), AVG(ram_percent), AVG(ram_used), MAX(ram_total), "
            "AVG(gpu_percent), AVG(vram_used), MAX(vram_total), MAX(gpu_temp), "
            "AVG(disk_percent), MAX(ram_percent), MAX(vram_used), COUNT(*) "
            "FROM samples WHERE ts >= ? GROUP BY CAST((ts - ?) / ? AS INTEGER) ORDER BY 1",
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
        return [dict(zip(keys, r, strict=True)) for r in rows]

    def sample_peaks(self, since: float | None) -> dict[str, Any]:
        where, args = ("WHERE ts >= ?", (since,)) if since is not None else ("", ())
        out: dict[str, Any] = {}
        for key, column in (
            ("ram_percent", "ram_percent"),
            ("vram_used", "vram_used"),
            ("gpu_percent", "gpu_percent"),
            ("cpu", "cpu"),
        ):
            rows = self._read(
                f"SELECT {column}, ts FROM samples {where} "  # noqa: S608
                f"{'AND' if where else 'WHERE'} {column} IS NOT NULL "
                f"ORDER BY {column} DESC LIMIT 1",
                args,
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
            "history": ["DELETE FROM samples", "DELETE FROM workload_samples"],
            "events": ["DELETE FROM events"],
            "content": ["DELETE FROM logs WHERE level = 'content'"],
            "logs": ["DELETE FROM logs"],
            "workloads": [
                f"DELETE FROM workloads WHERE {FINISHED}",  # noqa: S608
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


def _is_posix() -> bool:
    import os

    return os.name == "posix"
