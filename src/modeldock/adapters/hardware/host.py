"""CPU, RAM, disk and process readings through psutil."""

import platform
import time
from pathlib import Path

import psutil

from modeldock.resources.models import CpuStats, DiskStats, MemoryStats, ProcessStats


class HostProvider:
    source = "psutil"

    def __init__(self) -> None:
        self._processes: dict[int, psutil.Process] = {}
        self._tracked: dict[int, psutil.Process] = {}
        self._primed = False

    def prime(self) -> None:
        """CPU percentages need an earlier reading to compare against."""
        if not self._primed:
            psutil.cpu_percent()
            self.processes()
            time.sleep(0.2)
            self._primed = True

    def cpu(self) -> CpuStats:
        return CpuStats(
            name=platform.processor() or None,
            logical_cores=psutil.cpu_count(),
            physical_cores=psutil.cpu_count(logical=False),
            percent=psutil.cpu_percent(),
            temperature_c=self._temperature(),
        )

    def memory(self) -> MemoryStats:
        m = psutil.virtual_memory()
        return MemoryStats(total_bytes=m.total, available_bytes=m.available, percent=m.percent)

    def disk(self, path: Path) -> DiskStats:
        root = path.anchor or "/"
        d = psutil.disk_usage(root)
        return DiskStats(path=root, total_bytes=d.total, free_bytes=d.free, percent=d.percent)

    def processes(self) -> list[ProcessStats]:
        """Names and usage only. Command lines are never read."""
        seen: dict[int, psutil.Process] = {}
        result = []
        for current in psutil.process_iter():
            old = self._processes.get(current.pid)
            known = old is not None and old == current
            proc = old if known and old is not None else current
            try:
                with proc.oneshot():
                    name = proc.name()
                    percent = proc.cpu_percent()
                    try:
                        rss = proc.memory_info().rss
                    except psutil.AccessDenied:
                        rss = None
            except psutil.Error:
                continue
            seen[proc.pid] = proc
            result.append(
                ProcessStats(
                    pid=proc.pid,
                    name=name,
                    cpu_percent=percent if known else None,
                    rss_bytes=rss,
                )
            )
        self._processes = seen
        return result

    def usage_of(self, pids: set[int]) -> dict[int, tuple[float | None, int | None]]:
        """CPU percent (share of one core) and resident bytes for specific processes."""
        found: dict[int, tuple[float | None, int | None]] = {}
        for pid in pids:
            try:
                known = self._tracked.get(pid)
                proc = known if known is not None and known.is_running() else psutil.Process(pid)
                fresh = proc is not known
                with proc.oneshot():
                    percent = proc.cpu_percent()
                    rss = proc.memory_info().rss
                self._tracked[pid] = proc
                found[pid] = (None if fresh else percent, rss)  # first reading has no baseline
            except psutil.Error:
                self._tracked.pop(pid, None)
        for gone in set(self._tracked) - pids:
            del self._tracked[gone]
        return found

    @staticmethod
    def _temperature() -> float | None:
        read = getattr(psutil, "sensors_temperatures", None)  # absent on Windows and macOS
        if read is None:
            return None
        try:
            sensors = read()
        except OSError:
            return None
        for key in ("coretemp", "k10temp", "cpu_thermal"):
            if sensors.get(key):
                return float(sensors[key][0].current)
        return None
