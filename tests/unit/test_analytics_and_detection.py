from datetime import datetime, timedelta, timezone
from pathlib import Path

from modeldock import ModelDock
from modeldock.analytics import compute
from modeldock.core.models import RuntimeActivity, WorkloadOrigin, WorkloadStatus
from modeldock.resources.models import ProcessStats, ResourceSnapshot
from modeldock.workloads.detection import MIB, observe


def finished(
    dock: ModelDock,
    name: str,
    model: str,
    runtime: str,
    fail: bool = False,
    tokens: tuple[int, int] | None = None,
) -> str:
    job = dock.register_workload(name, model=model, runtime=runtime)

    started_at = datetime.now(timezone.utc)

    # Simulate an admitted workload without depending on host RAM telemetry.
    dock._workloads.update(
        job.id,
        status=WorkloadStatus.RUNNING,
        started_at=started_at,
    )

    if tokens:
        dock._workloads.update(
            job.id,
            input_tokens=tokens[0],
            output_tokens=tokens[1],
            first_token_at=started_at,
        )

    status = WorkloadStatus.FAILED if fail else WorkloadStatus.COMPLETED
    dock._workloads.finish(job.id, status)

    return job.id


def test_analytics_counts_only_what_was_recorded(tmp_path: Path) -> None:
    with ModelDock(data_dir=tmp_path, discover_runtimes=False) as dock:
        empty = dock.analytics("24h")
        assert empty.totals.workloads == 0 and empty.totals.success_rate is None
        assert empty.collected_since is None and empty.peaks.ram_percent is None
        finished(dock, "a", "m1", "ollama")
        finished(dock, "b", "m1", "ollama", fail=True)
        finished(dock, "c", "m2", "vllm")
        a = dock.analytics("24h")
        assert (a.totals.workloads, a.totals.completed, a.totals.failed) == (3, 2, 1)
        assert a.totals.success_rate == 2 / 3
        assert [u.name for u in a.by_model] == ["m1", "m2"] and a.by_model[0].failed == 1
        assert sum(b.count for b in a.latency_distribution) == 3
        assert a.models == ["m1", "m2"] and a.runtimes == ["ollama", "vllm"]
        assert a.throughput.samples == 0 and a.throughput.average_tokens_per_second is None
        only = dock.analytics("24h", model="m1")
        assert only.totals.workloads == 2
        assert dock.analytics("1h", runtime="vllm").totals.workloads == 1


def test_analytics_range_excludes_old_workloads_and_reads_incidents(
    tmp_path: Path,
) -> None:
    with ModelDock(data_dir=tmp_path, discover_runtimes=False) as dock:
        finished(dock, "a", "m", "r")

        later = datetime.now(timezone.utc) + timedelta(hours=3)
        db = dock._database()

        assert compute(db, "1h", now=later).totals.workloads == 0
        assert compute(db, "all", now=later).totals.workloads == 1

        # Isolate the incident-filtering test from workload lifecycle events.
        db.purge("events")

        dock.emit_event("resource.warning", "RAM is warning")
        dock.emit_event("workload.rejected", "too big")
        dock.emit_event("config.changed", "ignored")

        analytics = dock.analytics("1h")

        assert analytics.incident_count == 2
        assert {incident.type for incident in analytics.incidents} == {
            "resource.warning",
            "workload.rejected",
        }


def proc(pid: int, name: str, cpu: float = 0, vram: int = 0) -> ProcessStats:
    return ProcessStats(pid=pid, name=name, cpu_percent=cpu, rss_bytes=1, vram_bytes=vram or None)


def snap(*processes: ProcessStats) -> ResourceSnapshot:
    return ResourceSnapshot(
        timestamp=datetime.now(timezone.utc),
        cpu=None,
        memory=None,
        disk=None,
        gpus=[],
        processes=list(processes),
        sources=[],
        errors={},
    )


def test_detected_workloads_are_never_controllable() -> None:
    result = observe(
        snap(
            proc(10, "ollama", cpu=3, vram=900 * MIB),
            proc(20, "python", vram=512 * MIB),
            proc(30, "chrome", vram=50 * MIB),
            proc(40, "llama-server", cpu=80),
        ),
        {"ollama": RuntimeActivity(active_requests=2, source="test")},
        managed_pids=set(),
    )
    by_id = {w.id: w for w in result.workloads}
    assert by_id["ext:ollama"].origin is WorkloadOrigin.EXTERNAL
    assert by_id["ext:llama.cpp:40"].origin is WorkloadOrigin.EXTERNAL  # inferred from CPU
    assert by_id["unk:20"].origin is WorkloadOrigin.UNKNOWN
    assert "unk:30" not in by_id  # too little GPU memory to be a model workload
    assert "unk:10" not in by_id  # a known runtime is not an unknown process
    assert not any(w.controllable for w in result.workloads)
    assert result.usage["ext:ollama"].vram_bytes == 900 * MIB


def test_idle_runtime_and_own_processes_are_not_workloads() -> None:
    result = observe(
        snap(proc(10, "ollama", cpu=2), proc(99, "python", vram=800 * MIB)),
        {"ollama": RuntimeActivity(active_requests=0, source="test")},
        managed_pids={99},
    )
    assert result.workloads == []
    assert observe(None, {}, set()).workloads == []
