from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from modeldock import ModelDock, QueueFullError, ResourcePolicy, WorkloadError, WorkloadStatus
from modeldock.policies.engine import GIB, evaluate
from modeldock.resources.models import GpuStats, MemoryStats, ResourceSnapshot
from modeldock.workloads import manager as manager_module


def snapshot(used: int = 1, vram_totals: tuple[int | None, ...] = ()) -> ResourceSnapshot:
    memory = MemoryStats(total_bytes=10 * GIB, available_bytes=(10 - used) * GIB, percent=used * 10)
    gpus = [
        GpuStats(
            index=i,
            name=None,
            percent=None,
            temperature_c=None,
            vram_total_bytes=None if total is None else total * GIB,
            vram_used_bytes=None if total is None else 0,
        )
        for i, total in enumerate(vram_totals)
    ]
    return ResourceSnapshot(
        timestamp=datetime.now(timezone.utc),
        cpu=None,
        memory=memory,
        disk=None,
        gpus=gpus,
        processes=[],
        sources=[],
        errors={},
    )


def make(tmp_path: Path, **policy: object) -> ModelDock:
    dock = ModelDock(
        data_dir=tmp_path,
        discover_runtimes=False,
        resource_policy=ResourcePolicy.model_validate(policy),
    )
    dock._workloads._snapshot = snapshot
    return dock


def test_queue_limit_applies_to_pressure_waits(tmp_path: Path) -> None:
    with make(tmp_path, max_queue_length=0) as dock:
        dock._workloads._snapshot = lambda: snapshot(used=9)
        with pytest.raises(QueueFullError):
            dock.register_workload("held")
        assert dock.workloads() == []


def test_manual_start_cannot_jump_the_queue(tmp_path: Path) -> None:
    with make(tmp_path) as dock:
        first = dock.register_workload("waiting", priority=5)
        second = dock.register_workload("manual")
        dock._workloads._waiting.add(first.id)  # as if blocked inside `with`
        with pytest.raises(WorkloadError, match="ahead"):
            dock.start_workload(second.id)


def test_new_reading_between_check_and_start_does_not_cancel(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = iter(range(0, 100_000, 2))  # every call is past the one second cache
    fake = SimpleNamespace(monotonic=lambda: next(clock))
    monkeypatch.setattr(manager_module, "time", fake)
    readings = iter([1, 1, 9])  # register, queue check, then pressure
    with make(tmp_path) as dock:
        dock._workloads._snapshot = lambda: snapshot(used=next(readings, 1))
        with dock.workload("job", timeout=60):
            pass
        assert dock.workloads()[0].status is WorkloadStatus.COMPLETED


def test_estimate_must_fit_every_gpu() -> None:
    decision = evaluate(snapshot(vram_totals=(8, 24)), ResourcePolicy(), vram_estimate=12 * GIB)
    assert decision.action == "reject"


def test_unreadable_gpu_counts_as_unknown() -> None:
    policy = ResourcePolicy(on_unknown_telemetry="reject")
    assert evaluate(snapshot(vram_totals=(8, None)), policy).action == "reject"
