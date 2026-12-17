
"""NVIDIA GPU readings through NVML, with an nvidia-smi utilization fallback."""

import re
import shutil
import subprocess
from collections.abc import Callable
from typing import Any, TypeVar

from modeldock.resources.models import GpuStats

T = TypeVar("T")

NVIDIA_SMI_TIMEOUT_SECONDS = 2.0


def _try(read: Callable[[], T]) -> T | None:
    try:
        return read()
    except Exception:  # NVML raises per unsupported metric.
        return None


def _nvidia_smi_utilization(index: int) -> tuple[float | None, str | None]:
    """Read GPU utilization through NVIDIA's CLI when NVML cannot provide it."""
    executable = shutil.which("nvidia-smi")
    if executable is None:
        return None, "nvidia-smi was not found on PATH"

    try:
        result = subprocess.run(  # noqa: S603 - executable is resolved from PATH; shell=False and argv is fixed
            [
                executable,
                f"--id={index}",
                "--query-gpu=utilization.gpu",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=NVIDIA_SMI_TIMEOUT_SECONDS,
            check=True,
            shell=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return None, f"nvidia-smi failed: {exc}"

    lines = [line.strip() for line in result.stdout.splitlines() if line.strip()]
    if len(lines) != 1 or re.fullmatch(r"\d{1,3}", lines[0]) is None:
        return None, "nvidia-smi returned invalid utilization output"

    value = int(lines[0])
    if not 0 <= value <= 100:
        return None, f"nvidia-smi returned out-of-range utilization: {value}"

    return float(value), None


class NvidiaProvider:
    source = "nvml"

    def __init__(self, nvml: Any = None) -> None:
        self.error: str | None = None
        self.metric_errors: dict[int, str] = {}
        self.process_gpu_percent: dict[int, float] = {}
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
        self.metric_errors.clear()

        for i in range(n.nvmlDeviceGetCount()):
            h = n.nvmlDeviceGetHandleByIndex(i)
            mem = _try(lambda: n.nvmlDeviceGetMemoryInfo(h))

            try:
                util = n.nvmlDeviceGetUtilizationRates(h)
                percent = float(util.gpu)
            except Exception as exc:
                percent, fallback_error = _nvidia_smi_utilization(i)
                if percent is None:
                    self.metric_errors[i] = (
                        f"NVML utilization failed: {exc}; "
                        f"fallback failed: {fallback_error}"
                    )

            name = _try(lambda: n.nvmlDeviceGetName(h))
            temp = _try(lambda: n.nvmlDeviceGetTemperature(h, n.NVML_TEMPERATURE_GPU))

            gpus.append(
                GpuStats(
                    index=i,
                    name=name.decode() if isinstance(name, bytes) else name,
                    percent=percent,
                    vram_total_bytes=None if mem is None else mem.total,
                    vram_used_bytes=None if mem is None else mem.used,
                    temperature_c=temp,
                )
            )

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

            for u in (
                _try(
                    lambda: n.nvmlDeviceGetProcessUtilization(
                        h, self._last_seen.get(i, 0)
                    )
                )
                or []
            ):
                busy[u.pid] = max(busy.get(u.pid, 0.0), float(u.smUtil))
                self._last_seen[i] = max(
                    self._last_seen.get(i, 0), int(u.timeStamp)
                )

        self.process_gpu_percent = busy
        return gpus, vram

    def close(self) -> None:
        if self._ready:
            _try(self._nvml.nvmlShutdown)
            self._ready = False
