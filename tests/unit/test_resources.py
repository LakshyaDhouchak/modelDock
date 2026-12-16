from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient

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


def test_gpu_partial_support() -> None:
    gpus, vram = NvidiaProvider(FakeNvml()).sample()
    assert (gpus[0].vram_used_bytes, gpus[0].temperature_c, gpus[0].percent) == (40, None, None)
    assert vram == {7: 30}


def test_no_gpu() -> None:
    class Broken:
        def nvmlInit(self) -> None:
            raise OSError("no driver")

    provider = NvidiaProvider(Broken())
    assert provider.sample() == ([], {})
    assert provider.error


def test_history_is_bounded_and_served(tmp_path: Path) -> None:
    monitor = ResourceMonitor(tmp_path, 60, 2, 3, NvidiaProvider(FakeNvml()))
    for _ in range(3):
        snapshot = monitor.sample()
    assert len(monitor.history()) == 2
    assert snapshot.memory and snapshot.memory.total_bytes > 0
    assert len(snapshot.processes) <= 3
    app = create_app(Settings(data_dir=tmp_path), AdapterRegistry(), monitor=monitor)
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        assert client.get("/api/resources").json()["gpus"][0]["vram_total_bytes"] == 100
    assert not monitor.running
