
import subprocess
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient

import modeldock.adapters.hardware.nvidia as nvidia
from modeldock import Settings
from modeldock.adapters.base import AdapterRegistry
from modeldock.adapters.hardware.nvidia import NvidiaProvider
from modeldock.api.app import create_app
from modeldock.resources.monitor import ResourceMonitor


class FakeNvml:
    NVML_TEMPERATURE_GPU = 0

    def nvmlInit(self) -> None: ...

    def nvmlShutdown(self) -> None: ...

    def nvmlDeviceGetCount(self) -> int:
        return 1

    def nvmlDeviceGetHandleByIndex(self, i: int) -> int:
        return i

    def nvmlDeviceGetMemoryInfo(self, h: int) -> SimpleNamespace:
        return SimpleNamespace(total=100, used=40)

    def nvmlDeviceGetComputeRunningProcesses(self, h: int) -> list[SimpleNamespace]:
        return [SimpleNamespace(pid=7, usedGpuMemory=30)]


class UtilizationNvml(FakeNvml):
    def nvmlDeviceGetUtilizationRates(self, h: int) -> SimpleNamespace:
        return SimpleNamespace(gpu=0, memory=0)


class FailingUtilizationNvml(FakeNvml):
    def nvmlDeviceGetUtilizationRates(self, h: int) -> SimpleNamespace:
        raise RuntimeError("NVML utilization unavailable")


def test_gpu_partial_support(monkeypatch) -> None:
    monkeypatch.setattr(
        nvidia,
        "_nvidia_smi_utilization",
        lambda _: (None, "not available"),
    )

    gpus, vram = NvidiaProvider(FakeNvml()).sample()

    assert (gpus[0].vram_used_bytes, gpus[0].temperature_c, gpus[0].percent) == (
        40,
        None,
        None,
    )
    assert vram == {7: 30}


def test_nvml_zero_utilization_is_preserved() -> None:
    provider = NvidiaProvider(UtilizationNvml())

    gpus, _ = provider.sample()

    assert gpus[0].percent == 0.0
    assert provider.metric_errors == {}


def test_nvidia_smi_fallback_after_nvml_failure(monkeypatch) -> None:
    calls = []

    def fake_run(*args, **kwargs):
        calls.append((args, kwargs))
        return subprocess.CompletedProcess(args[0], 0, stdout="0\n", stderr="")

    monkeypatch.setattr(nvidia.shutil, "which", lambda _: "nvidia-smi")
    monkeypatch.setattr(nvidia.subprocess, "run", fake_run)

    provider = NvidiaProvider(FailingUtilizationNvml())
    gpus, _ = provider.sample()

    assert gpus[0].percent == 0.0
    assert len(calls) == 1
    assert calls[0][1]["timeout"] == nvidia.NVIDIA_SMI_TIMEOUT_SECONDS
    assert calls[0][1]["shell"] is False
    assert provider.metric_errors == {}


def test_nvidia_smi_failure_keeps_utilization_unknown(monkeypatch) -> None:
    monkeypatch.setattr(nvidia.shutil, "which", lambda _: None)

    provider = NvidiaProvider(FailingUtilizationNvml())
    gpus, _ = provider.sample()

    assert gpus[0].percent is None
    assert 0 in provider.metric_errors


def test_nvidia_smi_rejects_invalid_output(monkeypatch) -> None:
    monkeypatch.setattr(nvidia.shutil, "which", lambda _: "nvidia-smi")
    monkeypatch.setattr(
        nvidia.subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(
            args[0], 0, stdout="101\n", stderr=""
        ),
    )

    provider = NvidiaProvider(FailingUtilizationNvml())
    gpus, _ = provider.sample()

    assert gpus[0].percent is None
    assert "out-of-range utilization" in provider.metric_errors[0]


def test_no_gpu() -> None:
    class Broken:
        def nvmlInit(self) -> None:
            raise OSError("no driver")

    provider = NvidiaProvider(Broken())

    assert provider.sample() == ([], {})
    assert provider.error


def test_history_is_bounded_and_served(tmp_path: Path, monkeypatch) -> None:
    monitor = ResourceMonitor(tmp_path, 60, 2, 3, NvidiaProvider(FakeNvml()))

    # This test covers history and API behavior, not Windows process enumeration.
    monkeypatch.setattr(monitor._host, "processes", lambda: [])

    for _ in range(3):
        snapshot = monitor.sample()

    assert len(monitor.history()) == 2
    assert snapshot.memory and snapshot.memory.total_bytes > 0
    assert len(snapshot.processes) <= 3

    app = create_app(Settings(data_dir=tmp_path), AdapterRegistry(), monitor=monitor)

    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        response = client.get("/api/resources")
        assert response.status_code == 200
        assert response.json()["gpus"][0]["vram_total_bytes"] == 100

    assert not monitor.running