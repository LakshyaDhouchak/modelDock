from datetime import datetime, timezone

from modeldock import ResourcePolicy
from modeldock.policies.engine import GIB, PressureWatcher, evaluate
from modeldock.resources.models import MemoryStats, ResourceSnapshot


def snapshot(used: int) -> ResourceSnapshot:
    memory = MemoryStats(total_bytes=10 * GIB, available_bytes=(10 - used) * GIB, percent=used * 10)
    return ResourceSnapshot(
        timestamp=datetime.now(timezone.utc),
        cpu=None,
        memory=memory,
        disk=None,
        gpus=[],
        processes=[],
        sources=[],
        errors={},
    )


def test_decisions() -> None:
    policy = ResourcePolicy(max_ram_percent=80)
    ok = evaluate(snapshot(2), policy, ram_estimate=GIB)
    assert ok.action == "allow" and "VRAM usage cannot be measured" in ok.warnings
    held = evaluate(snapshot(2), policy, ram_estimate=4 * GIB, reserved_ram=3 * GIB)
    assert held.action == "queue"
    assert evaluate(snapshot(2), policy, ram_estimate=9 * GIB).action == "reject"
    assert evaluate(snapshot(9), policy).action == "queue"
    strict = ResourcePolicy(on_pressure="reject")
    assert evaluate(snapshot(9), strict).action == "reject"
    blind = ResourcePolicy(on_unknown_telemetry="reject")
    assert evaluate(snapshot(1), blind).action == "reject"


def test_warnings_only_on_change() -> None:
    events: list[str] = []
    watcher = PressureWatcher(ResourcePolicy, lambda kind, _: events.append(kind))
    for used in (2, 9, 9, 2):
        watcher.observe(snapshot(used))
    assert events == ["resource.warning", "resource.recovered"]
