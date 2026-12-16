"""NVIDIA GPU readings through NVML. Other GPU vendors are not supported."""

from collections.abc import Callable
from typing import Any, TypeVar

from modeldock.resources.models import GpuStats

T = TypeVar("T")


def _try(read: Callable[[], T]) -> T | None:
    try:
        return read()
    except Exception:  # NVML raises per unsupported metric
        return None


class NvidiaProvider:
    source = "nvml"

    def __init__(self, nvml: Any = None) -> None:
        self.error: str | None = None
        self.process_gpu_percent: dict[int, float] = {}  # empty when the driver gives none
        self._nvml = nvml
        self._ready = False
        self._last_seen: dict[int, int] = {}

    def _init(self) -> bool:
        if not self._ready:
            try:
                if self._nvml is None:
                    import pynvml

                    self._nvml = pynvml
                self._nvml.nvmlInit()
                self._ready, self.error = True, None
            except Exception as exc:
                self.error = f"NVIDIA telemetry unavailable: {exc}"
        return self._ready

    def sample(self) -> tuple[list[GpuStats], dict[int, int]]:
        """Return GPUs and VRAM bytes by process ID."""
        if not self._init():
            return [], {}
        n = self._nvml
        gpus: list[GpuStats] = []
        vram: dict[int, int] = {}
        busy: dict[int, float] = {}
        for i in range(n.nvmlDeviceGetCount()):
            h = n.nvmlDeviceGetHandleByIndex(i)
            mem = _try(lambda: n.nvmlDeviceGetMemoryInfo(h))
            util = _try(lambda: n.nvmlDeviceGetUtilizationRates(h))
            name = _try(lambda: n.nvmlDeviceGetName(h))
            temp = _try(lambda: n.nvmlDeviceGetTemperature(h, n.NVML_TEMPERATURE_GPU))
            gpus.append(
                GpuStats(
                    index=i,
                    name=name.decode() if isinstance(name, bytes) else name,
                    percent=None if util is None else util.gpu,
                    vram_total_bytes=None if mem is None else mem.total,
                    vram_used_bytes=None if mem is None else mem.used,
                    temperature_c=temp,
                )
            )
            # A process can appear in both lists, so take the maximum per GPU.
            used: dict[int, int] = {}
            for query in (
                "nvmlDeviceGetComputeRunningProcesses",
                "nvmlDeviceGetGraphicsRunningProcesses",
            ):
                for p in _try(lambda: getattr(n, query)(h)) or []:
                    if p.usedGpuMemory is not None:
                        used[p.pid] = max(used.get(p.pid, 0), p.usedGpuMemory)
            for pid, size in used.items():
                vram[pid] = vram.get(pid, 0) + size
            # Per-process utilisation is not offered by every driver or GPU.
            for u in (
                _try(lambda: n.nvmlDeviceGetProcessUtilization(h, self._last_seen.get(i, 0))) or []
            ):
                busy[u.pid] = max(busy.get(u.pid, 0.0), float(u.smUtil))
                self._last_seen[i] = max(self._last_seen.get(i, 0), int(u.timeStamp))
        self.process_gpu_percent = busy
        return gpus, vram

    def close(self) -> None:
        if self._ready:
            _try(self._nvml.nvmlShutdown)
            self._ready = False
