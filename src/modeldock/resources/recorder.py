"""Stores resource history locally so analytics only ever report what was measured."""

import time
from collections.abc import Callable

from modeldock.core.config import Settings
from modeldock.resources.models import ResourceSnapshot
from modeldock.storage.database import Database

PRUNE_EVERY = 3600.0


class HistoryRecorder:
    def __init__(self, database: Callable[[], Database], settings: Callable[[], Settings]) -> None:
        self._db = database
        self._settings = settings
        self._last_sample = 0.0
        self._last_prune = 0.0

    def observe(self, snapshot: ResourceSnapshot) -> None:
        settings = self._settings()
        db = self._db()
        ts = snapshot.timestamp.timestamp()
        for usage in snapshot.workload_usage:
            db.add_workload_sample(
                usage.workload_id,
                ts,
                usage.cpu_percent,
                usage.rss_bytes,
                usage.vram_bytes,
                usage.gpu_percent,
            )
        if ts - self._last_sample >= settings.persist_interval:
            self._last_sample = ts
            db.add_sample(ts, self._row(snapshot))
        if time.monotonic() - self._last_prune >= PRUNE_EVERY or self._last_prune == 0.0:
            self._last_prune = time.monotonic()
            db.prune_samples(time.time() - settings.history_retention_days * 86400)

    @staticmethod
    def _row(s: ResourceSnapshot) -> dict[str, float | int | None]:
        used = [g.vram_used_bytes for g in s.gpus if g.vram_used_bytes is not None]
        total = [g.vram_total_bytes for g in s.gpus if g.vram_total_bytes is not None]
        util = [g.percent for g in s.gpus if g.percent is not None]
        temps = [g.temperature_c for g in s.gpus if g.temperature_c is not None]
        return {
            "cpu": s.cpu.percent if s.cpu else None,
            "ram_percent": s.memory.percent if s.memory else None,
            "ram_used": s.memory.total_bytes - s.memory.available_bytes if s.memory else None,
            "ram_total": s.memory.total_bytes if s.memory else None,
            "gpu_percent": max(util) if util else None,
            "vram_used": sum(used) if used else None,
            "vram_total": sum(total) if total else None,
            "gpu_temp": max(temps) if temps else None,
            "disk_percent": s.disk.percent if s.disk else None,
        }
