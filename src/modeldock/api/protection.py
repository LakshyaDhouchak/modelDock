from collections.abc import Callable

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from modeldock.core.config import ResourcePolicy
from modeldock.core.models import WorkloadStatus
from modeldock.policies.engine import Decision, Level, Usage, level, measured
from modeldock.resources.monitor import ResourceMonitor
from modeldock.workloads.manager import WorkloadManager


class ProtectionStatus(BaseModel):
    policy: ResourcePolicy
    pressure: Level
    usage: list[Usage]
    running: int
    queued: int
    warnings: list[str]
    admission_summary: list[str]  # the rules in plain words


def _summary(policy: ResourcePolicy) -> list[str]:
    lines = [
        f"Run at most {policy.max_concurrent_workloads} managed workload(s) at once; "
        f"hold at most {policy.max_queue_length} in the queue.",
        f"Keep system RAM at or below {policy.max_ram_percent:g}% and each GPU's VRAM at or "
        f"below {policy.max_vram_percent:g}%.",
        "When a workload would exceed a budget: "
        + (
            "wait in the queue until it fits."
            if policy.on_pressure == "queue"
            else "reject it immediately."
        ),
        "Estimates that could never fit the budget are rejected.",
        "Queue order: "
        + (
            "highest priority first, then oldest."
            if policy.queue_order == "priority"
            else "oldest first."
        ),
        "When usage cannot be measured: "
        + (
            "allow the workload and warn."
            if policy.on_unknown_telemetry == "allow"
            else "reject the workload."
        ),
    ]
    if policy.max_workload_ram_bytes or policy.max_workload_vram_bytes:
        lines.append("Per-workload limits apply to the estimates you supply.")
    return lines


def _warnings(usage: list[Usage], policy: ResourcePolicy, running: int, queued: int) -> list[str]:
    found = []
    for u in usage:
        state = level(u, policy)
        if state in ("warning", "critical"):
            found.append(
                f"{u.resource.upper()} is {state}: {u.used_bytes / 1024**3:.1f} GiB measured of "
                f"{u.budget_bytes / 1024**3:.1f} GiB budget"
            )
    if policy.max_queue_length and queued >= max(1, int(policy.max_queue_length * 0.8)):
        found.append(f"Queue is nearly full ({queued} of {policy.max_queue_length})")
    if running >= policy.max_concurrent_workloads:
        found.append("Concurrent workload limit reached; new workloads will wait")
    return found


def protection_status(manager: WorkloadManager, monitor: ResourceMonitor) -> ProtectionStatus:
    policy = manager.policy()
    usage = measured(monitor.latest(), policy)
    levels = {level(u, policy) for u in usage}
    worst: Level = "unknown"
    for candidate in ("ok", "warning", "critical"):
        if candidate in levels:
            worst = candidate
    running = len(manager.list(WorkloadStatus.RUNNING))
    queued = len(manager.list(WorkloadStatus.QUEUED))
    return ProtectionStatus(
        policy=policy,
        pressure=worst,
        usage=usage,
        running=running,
        queued=queued,
        warnings=_warnings(usage, policy, running, queued),
        admission_summary=_summary(policy),
    )


def protection_router(
    manager: WorkloadManager,
    monitor: ResourceMonitor,
    authorize: Callable[..., None],
    configure: Callable[[ResourcePolicy], None] | None,
) -> APIRouter:
    router = APIRouter(prefix="/api/protection")

    @router.get("")
    def status() -> ProtectionStatus:
        return protection_status(manager, monitor)

    @router.get("/check")
    def check(
        ram_estimate: int | None = Query(None, ge=0), vram_estimate: int | None = Query(None, ge=0)
    ) -> Decision:
        return manager.check(ram_estimate, vram_estimate)

    if configure:

        @router.put("/policy", dependencies=[Depends(authorize)])
        def set_policy(policy: ResourcePolicy) -> ResourcePolicy:
            configure(policy)  # the SDK hook saves it to settings.json
            return policy

    return router
