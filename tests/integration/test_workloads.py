import threading
import time
from pathlib import Path

import pytest

from modeldock import ModelDock, QueueFullError, ResourcePolicy, WorkloadCancelled, WorkloadStatus


def make(tmp_path: Path, queue: int = 5) -> ModelDock:
    policy = ResourcePolicy(
        max_concurrent_workloads=1,
        max_queue_length=queue,
        max_ram_percent=100,
        max_vram_percent=100,
    )
    return ModelDock(data_dir=tmp_path, resource_policy=policy, discover_runtimes=False)


def test_priority_queue(tmp_path: Path) -> None:
    order: list[str] = []
    with make(tmp_path) as dock:

        def run(name: str, priority: int) -> None:
            with dock.workload(name, priority=priority, timeout=10):
                order.append(name)

        with dock.workload("first"):
            threads = [threading.Thread(target=run, args=a) for a in (("low", 0), ("high", 5))]
            for t in threads:
                t.start()
            while len(dock.workloads(WorkloadStatus.QUEUED)) < 2:
                time.sleep(0.01)
            time.sleep(0.2)
            assert order == []
        for t in threads:
            t.join(10)
        assert order == ["high", "low"]


def test_outcomes_logs_and_limits(tmp_path: Path) -> None:
    with make(tmp_path, queue=0) as dock:
        with pytest.raises(ValueError):
            with dock.workload("bad") as session:
                session.log("api_key=abc123 starting")
                raise ValueError("private prompt text")
        failed = dock.workloads(WorkloadStatus.FAILED)[0]
        assert failed.error == "ValueError" and failed.duration_seconds is not None
        assert dock.workload_logs(failed.id)[0].message == "api_key=[redacted] starting"
        with pytest.raises(WorkloadCancelled):
            with dock.workload("stop") as session:
                with pytest.raises(QueueFullError):
                    dock.workload("extra")
                dock.cancel_workload(session.id)
                session.check_cancelled()
        assert [w.name for w in dock.workloads(WorkloadStatus.CANCELLED)] == ["stop"]


def test_interrupted_workloads_are_failed(tmp_path: Path) -> None:
    with make(tmp_path) as dock:
        job = dock.register_workload("orphan")
        dock._database().save_workload(job.model_copy(update={"owner": "999999999:0"}))
    with make(tmp_path) as dock:
        assert dock.workloads()[0].status is WorkloadStatus.FAILED
