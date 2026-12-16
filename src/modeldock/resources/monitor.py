"""Periodic sampling with bounded in-memory history."""

import logging
import threading
from collections import deque
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import TypeVar

from modeldock.adapters.hardware import GpuProvider, HardwareRegistry
from modeldock.adapters.hardware.host import HostProvider
from modeldock.adapters.hardware.nvidia import NvidiaProvider
from modeldock.core.models import WorkloadUsage
from modeldock.resources.models import GpuStats, ProcessStats, ResourceSnapshot

T = TypeVar("T")
EXTRA_KEPT = 20  # recognised runtime processes kept beyond the top-N list
MONITOR_STOP_TIMEOUT_SECONDS = 1


class ResourceMonitor:
    def __init__(
        self,
        data_dir: Path,
        interval: float,
        history_size: int,
        process_limit: int,
        gpu: GpuProvider | None = None,
        hardware: HardwareRegistry | None = None,
    ) -> None:
        self.listeners: list[Callable[[ResourceSnapshot], None]] = []
        # Returns (workload id, process id) for managed workloads that are running.
        self.track: Callable[[], list[tuple[str, int | None]]] | None = None
        # True for process names that must always be reported (known runtimes).
        self.keep: Callable[[str], bool] | None = None
        self.hardware = hardware or HardwareRegistry([gpu or NvidiaProvider()])
        self._data_dir = data_dir
        self._interval = interval
        self._limit = process_limit
        self._host = HostProvider()
        self._history: deque[ResourceSnapshot] = deque(maxlen=history_size)
        self._lock = threading.Lock()
        self._sample_lock = threading.Lock()
        self._provider_close_lock = threading.Lock()
        self._providers_closed = False
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    @property
    def interval(self) -> float:
        return self._interval

    def set_interval(self, seconds: float) -> None:
        self._interval = seconds

    def set_process_limit(self, limit: int) -> None:
        self._limit = limit

    def sample(self) -> ResourceSnapshot:
        with self._sample_lock:
            errors: dict[str, str] = {}

            def read(key: str, fn: Callable[[], T]) -> T | None:
                try:
                    return fn()
                except Exception as exc:  # one failed metric must not stop monitoring
                    errors[key] = str(exc)
                    return None

            read("prime", self._host.prime)
            cpu = read("cpu", self._host.cpu)
            memory = read("memory", self._host.memory)
            disk = read("disk", lambda: self._host.disk(self._data_dir))
            gpus, vram, busy, gpu_sources = self._read_gpus(errors)
            processes: list[ProcessStats] = read("processes", self._host.processes) or []
            for p in processes:
                p.vram_bytes = vram.get(p.pid)
            processes.sort(key=lambda p: (p.vram_bytes or 0, p.rss_bytes or 0), reverse=True)
            top = processes[: self._limit]
            if self.keep is not None:
                shown = {p.pid for p in top}
                top += [
                    p for p in processes[self._limit :] if self.keep(p.name) and p.pid not in shown
                ][:EXTRA_KEPT]
            usage = read("workloads", lambda: self._workload_usage(vram, busy)) or []
            snapshot = ResourceSnapshot(
                timestamp=datetime.now(timezone.utc),
                cpu=cpu,
                memory=memory,
                disk=disk,
                gpus=gpus,
                processes=top,
                sources=[self._host.source, *gpu_sources],
                errors=errors,
                workload_usage=usage,
                interval_seconds=self._interval,
            )
            with self._lock:
                self._history.append(snapshot)
        for listener in list(self.listeners):
            try:
                listener(snapshot)
            except Exception:  # a failed listener must not stop monitoring
                logging.getLogger(__name__).exception("Sample listener failed")
        return snapshot

    def _read_gpus(
        self, errors: dict[str, str]
    ) -> tuple[list[GpuStats], dict[int, int], dict[int, float], list[str]]:
        gpus: list[GpuStats] = []
        vram: dict[int, int] = {}
        busy: dict[int, float] = {}
        sources: list[str] = []
        problems: list[str] = []
        for provider in self.hardware.providers():
            try:
                found, by_pid = provider.sample()
            except Exception as exc:  # a broken provider must not hide the others
                problems.append(f"{provider.source}: {exc}")
                continue
            if provider.error:
                problems.append(provider.error)
            if found:
                sources.append(provider.source)
            offset = len(gpus)
            gpus += [g.model_copy(update={"index": offset + i}) for i, g in enumerate(found)]
            for pid, size in by_pid.items():
                vram[pid] = vram.get(pid, 0) + size
            for pid, percent in provider.process_gpu_percent.items():
                busy[pid] = max(busy.get(pid, 0.0), percent)
        if problems:
            errors["gpu"] = "; ".join(problems)
        return gpus, vram, busy, sources

    def _workload_usage(self, vram: dict[int, int], busy: dict[int, float]) -> list[WorkloadUsage]:
        tracked = self.track() if self.track else []
        pids = {pid for _, pid in tracked if pid is not None}
        measured = self._host.usage_of(pids)
        result = []
        for workload_id, pid in tracked:
            cpu, rss = measured.get(pid, (None, None)) if pid is not None else (None, None)
            result.append(
                WorkloadUsage(
                    workload_id=workload_id,
                    pid=pid,
                    cpu_percent=cpu,
                    rss_bytes=rss,
                    vram_bytes=vram.get(pid) if pid is not None else None,
                    gpu_percent=busy.get(pid) if pid is not None else None,
                )
            )
        return result

    def latest(self) -> ResourceSnapshot:
        with self._lock:
            last = self._history[-1] if self._history and self.running else None
        return last or self.sample()

    def last(self) -> ResourceSnapshot | None:
        """Most recent reading without taking a new one."""
        with self._lock:
            return self._history[-1] if self._history else None

    def history(self) -> list[ResourceSnapshot]:
        with self._lock:
            return list(self._history)

    def start(self) -> None:
        if self.running:
            return

        with self._provider_close_lock:
            self._providers_closed = False

        self._stop.clear()
        self._thread = threading.Thread(
            target=self._run,
            name="modeldock-monitor",
            daemon=True,
        )
        self._thread.start()

    def _run(self) -> None:
        try:
            while not self._stop.is_set():
                try:
                    self.sample()
                except Exception:
                    logging.getLogger(__name__).exception("Sampling failed")

                self._stop.wait(self._interval)
        finally:
            self._close_providers()

    def stop(self) -> None:
        self._stop.set()
        thread = self._thread

        if thread is not None:
            if thread is threading.current_thread():
                return

            thread.join(timeout=MONITOR_STOP_TIMEOUT_SECONDS)

            # Never discard a live thread or close hardware it may still use.
            if thread.is_alive():
                return

            if self._thread is thread:
                self._thread = None

        self._close_providers()

    def _close_providers(self) -> None:
        """Close hardware providers after all sampling has finished."""
        with self._sample_lock:
            with self._provider_close_lock:
                if self._providers_closed:
                    return

                for provider in self.hardware.providers():
                    try:
                        provider.close()
                    except Exception:
                        logging.getLogger(__name__).exception(
                            "Failed to close hardware provider %s",
                            provider.source,
                        )

                self._providers_closed = True
