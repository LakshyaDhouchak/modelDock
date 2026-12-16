from collections.abc import Callable
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from modeldock.core.errors import WorkloadError
from modeldock.core.models import (
    LogEntry,
    Workload,
    WorkloadOrigin,
    WorkloadStatus,
    WorkloadUsage,
)
from modeldock.resources.monitor import ResourceMonitor
from modeldock.storage.database import Database
from modeldock.workloads.detection import WorkloadObserver
from modeldock.workloads.manager import WorkloadManager


class WorkloadRow(Workload):
    usage: WorkloadUsage | None = None  # measured for the owning process, when running


class UsagePoint(BaseModel):
    ts: float
    cpu: float | None
    rss: int | None
    vram: int | None
    gpu: float | None


class TimelineEvent(BaseModel):
    at: datetime
    kind: Literal["queued", "started", "finished"]
    label: str


class WorkloadDetail(BaseModel):
    workload: WorkloadRow
    logs: list[LogEntry]
    cancellable: bool  # only the owning process can cancel
    usage_history: list[UsagePoint]
    timeline: list[TimelineEvent]
    content_capture: bool
    notes: list[str]


def _timeline(w: Workload) -> list[TimelineEvent]:
    events = []
    if w.created_at:
        events.append(TimelineEvent(at=w.created_at, kind="queued", label="Queued"))
    if w.started_at:
        waited = (
            f" after {w.queue_seconds:.1f} s in the queue" if w.queue_seconds is not None else ""
        )
        events.append(TimelineEvent(at=w.started_at, kind="started", label=f"Started{waited}"))
    if w.finished_at:
        events.append(
            TimelineEvent(at=w.finished_at, kind="finished", label=w.status.value.capitalize())
        )
    return events


def _live(w: Workload, usage: dict[str, WorkloadUsage]) -> WorkloadUsage | None:
    """Current usage only makes sense while the workload is running."""
    return usage.get(w.id) if w.status is WorkloadStatus.RUNNING else None


def workload_router(
    manager: WorkloadManager,
    authorize: Callable[..., None],
    observer: WorkloadObserver | None = None,
    monitor: ResourceMonitor | None = None,
    database: Callable[[], Database] | None = None,
) -> APIRouter:
    router = APIRouter(prefix="/api/workloads")

    def usage_map() -> dict[str, WorkloadUsage]:
        found: dict[str, WorkloadUsage] = {}
        snapshot = monitor.last() if monitor else None
        if snapshot:
            found.update({u.workload_id: u for u in snapshot.workload_usage})
        if observer:
            found.update(observer.observe().usage)
        return found

    @router.get("")
    def workloads(
        status: WorkloadStatus | None = None,
        origin: WorkloadOrigin | None = None,
        limit: int = Query(500, ge=1, le=1000),
    ) -> list[WorkloadRow]:
        usage = usage_map()
        rows: list[Workload] = []
        if origin in (None, WorkloadOrigin.MANAGED):
            rows += manager.list(status)[-limit:]
        if observer and status in (None, WorkloadStatus.RUNNING):
            rows += [w for w in observer.observe().workloads if origin in (None, w.origin)]
        return [WorkloadRow(**w.model_dump(), usage=_live(w, usage)) for w in rows]

    @router.get("/{id_}")
    def detail(id_: str) -> WorkloadDetail:
        usage = usage_map()
        notes: list[str] = []
        history: list[UsagePoint] = []
        try:
            if id_.startswith(("ext:", "unk:")):
                found = [
                    w for w in (observer.observe().workloads if observer else []) if w.id == id_
                ]
                if not found:
                    raise WorkloadError(f"No longer detected: {id_}")
                workload, logs, cancellable = found[0], [], False
                notes.append(
                    "Detected from outside ModelDock. It is shown for visibility only "
                    "and ModelDock cannot cancel or limit it."
                )
            else:
                workload = manager.get(id_)
                logs, cancellable = manager.logs(id_), manager.owns(id_)
                if database:
                    history = [UsagePoint(**p) for p in database().workload_samples(id_)]
                if workload.owner:
                    notes.append(
                        "CPU, RAM and VRAM are measured for the owning process "
                        f"(PID {workload.pid}); other code in that process is included."
                    )
        except WorkloadError as exc:
            raise HTTPException(404, str(exc)) from exc
        return WorkloadDetail(
            workload=WorkloadRow(**workload.model_dump(), usage=_live(workload, usage)),
            logs=logs,
            cancellable=cancellable,
            usage_history=history,
            timeline=_timeline(workload),
            content_capture=manager.content_enabled(),
            notes=notes,
        )

    @router.post("/{id_}/cancel", dependencies=[Depends(authorize)])
    def cancel(id_: str) -> Workload:
        if id_.startswith(("ext:", "unk:")):
            raise HTTPException(409, "ModelDock does not control workloads it did not start")
        try:
            return manager.cancel(id_)
        except WorkloadError as exc:
            raise HTTPException(409, str(exc)) from exc

    return router
