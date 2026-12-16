"""Admission decisions and pressure warnings. Pure measurement in, explanation out."""

from collections.abc import Callable
from typing import Literal

from pydantic import BaseModel

from modeldock.core.config import ResourcePolicy
from modeldock.resources.models import ResourceSnapshot

Level = Literal["ok", "warning", "critical", "unknown"]
GIB = 1024**3


class Decision(BaseModel):
    action: Literal["allow", "queue", "reject"]
    reasons: list[str]
    warnings: list[str]


class Usage(BaseModel):
    resource: str
    used_bytes: int
    total_bytes: int
    budget_bytes: int


def measured(snapshot: ResourceSnapshot, policy: ResourcePolicy) -> list[Usage]:
    found = []
    if snapshot.memory:
        m = snapshot.memory
        found.append(
            Usage(
                resource="ram",
                used_bytes=m.total_bytes - m.available_bytes,
                total_bytes=m.total_bytes,
                budget_bytes=int(m.total_bytes * policy.max_ram_percent / 100),
            )
        )
    for g in snapshot.gpus:
        if g.vram_used_bytes is not None and g.vram_total_bytes:
            found.append(
                Usage(
                    resource=f"vram:{g.index}",
                    used_bytes=g.vram_used_bytes,
                    total_bytes=g.vram_total_bytes,
                    budget_bytes=int(g.vram_total_bytes * policy.max_vram_percent / 100),
                )
            )
    return found


def level(usage: Usage, policy: ResourcePolicy) -> Level:
    margin = usage.total_bytes * policy.warning_margin_percent / 100
    if usage.used_bytes >= usage.budget_bytes:
        return "critical"
    return "warning" if usage.used_bytes >= usage.budget_bytes - margin else "ok"


def evaluate(
    snapshot: ResourceSnapshot,
    policy: ResourcePolicy,
    *,
    running: int = 0,
    ram_estimate: int | None = None,
    vram_estimate: int | None = None,
    reserved_ram: int = 0,
    reserved_vram: int = 0,
) -> Decision:
    rejects: list[str] = []
    pressure: list[str] = []
    waits: list[str] = []
    warnings: list[str] = []
    usages = measured(snapshot, policy)
    for kind, estimate, reserved, limit in (
        ("ram", ram_estimate, reserved_ram, policy.max_workload_ram_bytes),
        ("vram", vram_estimate, reserved_vram, policy.max_workload_vram_bytes),
    ):
        label = kind.upper()
        if estimate is not None and limit is not None and estimate > limit:
            rejects.append(f"{label} estimate exceeds the per-workload limit")
        matching = [u for u in usages if u.resource.startswith(kind)]
        unreadable = kind == "vram" and any(
            g.vram_used_bytes is None or not g.vram_total_bytes for g in snapshot.gpus
        )
        if not matching or unreadable:
            text = f"{label} usage cannot be measured"
            (rejects if policy.on_unknown_telemetry == "reject" else warnings).append(text)
        if not matching:
            continue
        if estimate is not None and estimate > min(u.budget_bytes for u in matching):
            rejects.append(f"{label} estimate can never fit the budget")
        for u in matching:
            # The target GPU is unknown, so every GPU must have room.
            projected = u.used_bytes + reserved + (estimate or 0)
            if u.used_bytes >= u.budget_bytes or projected > u.budget_bytes:
                pressure.append(
                    f"{u.resource}: {u.used_bytes / GIB:.1f} GiB measured + "
                    f"{(reserved + (estimate or 0)) / GIB:.1f} GiB estimated exceeds "
                    f"{u.budget_bytes / GIB:.1f} GiB budget"
                )
            elif level(u, policy) == "warning":
                warnings.append(f"{u.resource} is close to its budget")
    if running >= policy.max_concurrent_workloads:
        waits.append("Concurrent workload limit reached")
    if policy.on_pressure == "reject":
        rejects += pressure
    else:
        waits += pressure
    if rejects:
        return Decision(action="reject", reasons=rejects, warnings=warnings)
    return Decision(action="queue" if waits else "allow", reasons=waits, warnings=warnings)


class PressureWatcher:
    """Emit an event only when a resource changes level."""

    def __init__(
        self, policy: Callable[[], ResourcePolicy], emit: Callable[[str, str], object]
    ) -> None:
        self._policy = policy
        self._emit = emit
        self._levels: dict[str, Level] = {}

    def observe(self, snapshot: ResourceSnapshot) -> None:
        policy = self._policy()
        for usage in measured(snapshot, policy):
            now = level(usage, policy)
            before = self._levels.get(usage.resource, "ok")
            self._levels[usage.resource] = now
            if now != before:
                kind = "resource.recovered" if now == "ok" else "resource.warning"
                self._emit(kind, f"{usage.resource} is {now}")
