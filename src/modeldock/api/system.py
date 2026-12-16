"""Overview, settings, history and analytics routes."""

import platform
import socket
import sys
import time
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from modeldock.adapters.manager import RuntimeManager
from modeldock.analytics import Analytics, compute
from modeldock.analytics.service import Range
from modeldock.api.hooks import Hooks
from modeldock.api.protection import protection_status
from modeldock.core.config import Settings
from modeldock.core.errors import ConfigurationError, StorageError
from modeldock.core.models import ConnectionState, WorkloadStatus
from modeldock.policies.engine import Level
from modeldock.resources.models import HistoryPoint
from modeldock.resources.monitor import ResourceMonitor
from modeldock.storage.database import Database
from modeldock.workloads.manager import WorkloadManager

TREND_SPANS = {"1h": 3600, "6h": 6 * 3600, "24h": 86400, "7d": 7 * 86400, "30d": 30 * 86400}


class Environment(BaseModel):
    name: str
    hostname: str
    platform: str
    python: str
    version: str
    data_dir: str


class Telemetry(BaseModel):
    monitoring: bool
    last_sample_at: datetime | None
    age_seconds: float | None
    interval_seconds: float
    sources: list[str]
    errors: dict[str, str]


class Counts(BaseModel):
    running_workloads: int
    queued_workloads: int
    detected_workloads: int  # started outside ModelDock
    runtimes_total: int
    runtimes_connected: int
    runtimes_failing: int


class Overview(BaseModel):
    status: Literal["starting", "healthy", "attention", "critical"]
    reasons: list[str]
    pressure: Level
    environment: Environment
    telemetry: Telemetry
    counts: Counts
    storage_ok: bool
    recovered_database: str | None


class SettingsView(BaseModel):
    monitoring_interval: float
    history_retention_days: int
    event_retention: int
    persist_interval: float
    process_limit: int
    capture_content: bool
    environment_name: str
    data_dir: str
    host: str
    port: int
    version: str
    runtime_endpoints: dict[str, str]
    stored_samples: int
    history_since: datetime | None


class SettingsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    monitoring_interval: float | None = Field(None, ge=0.5, le=60)
    history_retention_days: int | None = Field(None, ge=1, le=365)
    event_retention: int | None = Field(None, ge=100, le=1_000_000)
    persist_interval: float | None = Field(None, ge=1, le=600)
    process_limit: int | None = Field(None, ge=1, le=100)
    capture_content: bool | None = None
    environment_name: str | None = Field(None, max_length=64)


class PurgeBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scope: Literal["history", "events", "content", "logs", "workloads"]


class Trends(BaseModel):
    range: str
    points: list[HistoryPoint]
    first_sample_at: datetime | None
    interval_seconds: float


def system_router(
    settings: Callable[[], Settings],
    runtimes: RuntimeManager,
    monitor: ResourceMonitor,
    workloads: WorkloadManager | None,
    database: Callable[[], Database] | None,
    authorize: Callable[..., None],
    hooks: Hooks,
    version: str,
) -> APIRouter:
    router = APIRouter(prefix="/api")

    @router.get("/overview")
    def overview() -> Overview:
        current = settings()
        last = monitor.last()
        now = datetime.now(timezone.utc)
        age = (now - last.timestamp).total_seconds() if last else None
        health = runtimes.cached_health()
        failing = sum(h.state is ConnectionState.ERROR for h in health.values())
        connected = sum(h.state is ConnectionState.CONNECTED for h in health.values())
        pressure: Level = "unknown"
        running = queued = 0
        storage_ok, recovered = True, None
        if database:
            try:
                db = database()
                storage_ok = db.ping()
                recovered = str(db.recovered_from.name) if db.recovered_from else None
            except StorageError:
                storage_ok = False
        if workloads and storage_ok:
            status = protection_status(workloads, monitor)
            pressure, running, queued = status.pressure, status.running, status.queued
        detected = 0
        if hooks.observer:
            detected = len(hooks.observer.observe().workloads)

        reasons: list[str] = []
        state: Literal["starting", "healthy", "attention", "critical"] = "healthy"
        if last is None or not monitor.running:
            state = "starting"
            reasons.append("Telemetry has not started yet")
        stale = age is not None and age > max(10.0, monitor.interval * 5)
        if stale:
            state = "attention"
            reasons.append(f"Telemetry is stale ({age:.0f} s old)")
        if last and ("cpu" in last.errors or "memory" in last.errors):
            state = "attention"
            reasons.append("CPU or memory telemetry is failing")
        if failing:
            state = "attention"
            reasons.append(f"{failing} runtime(s) reachable but failing")
        if pressure == "warning":
            state = "attention"
            reasons.append("Resource usage is close to its budget")
        if pressure == "critical":
            state = "critical"
            reasons.append("A resource budget is exceeded")
        if not storage_ok:
            state = "critical"
            reasons.append("Local storage is unavailable")
        if recovered:
            state = "attention" if state == "healthy" else state
            reasons.append(f"A damaged database was set aside as {recovered}")
        return Overview(
            status=state,
            reasons=reasons,
            pressure=pressure,
            environment=Environment(
                name=current.environment_name or socket.gethostname(),
                hostname=socket.gethostname(),
                platform=f"{platform.system()} {platform.release()}",
                python=sys.version.split()[0],
                version=version,
                data_dir=str(current.data_dir),
            ),
            telemetry=Telemetry(
                monitoring=monitor.running,
                last_sample_at=last.timestamp if last else None,
                age_seconds=age,
                interval_seconds=monitor.interval,
                sources=last.sources if last else [],
                errors=last.errors if last else {},
            ),
            counts=Counts(
                running_workloads=running,
                queued_workloads=queued,
                detected_workloads=detected,
                runtimes_total=len(runtimes.registry.names()),
                runtimes_connected=connected,
                runtimes_failing=failing,
            ),
            storage_ok=storage_ok,
            recovered_database=recovered,
        )

    def view() -> SettingsView:
        s = settings()
        samples, since = 0, None
        if database:
            try:
                db = database()
                samples = db.sample_count()
                first = db.first_sample_time()
                since = datetime.fromtimestamp(first, timezone.utc) if first else None
            except StorageError:
                pass
        endpoints = {
            n: str(getattr(runtimes.registry.get(n), "endpoint", ""))
            for n in runtimes.registry.names()
            if getattr(runtimes.registry.get(n), "endpoint", None)
        }
        return SettingsView(
            monitoring_interval=s.monitoring_interval,
            history_retention_days=s.history_retention_days,
            event_retention=s.event_retention,
            persist_interval=s.persist_interval,
            process_limit=s.process_limit,
            capture_content=s.capture_content,
            environment_name=s.environment_name,
            data_dir=str(s.data_dir),
            host=s.host,
            port=s.port,
            version=version,
            runtime_endpoints=endpoints,
            stored_samples=samples,
            history_since=since,
        )

    @router.get("/settings")
    def get_settings() -> SettingsView:
        return view()

    if hooks.update_settings:
        update = hooks.update_settings

        @router.put("/settings", dependencies=[Depends(authorize)])
        def put_settings(body: SettingsUpdate) -> SettingsView:
            changes: dict[str, Any] = body.model_dump(exclude_none=True)
            try:
                update(changes)
            except ConfigurationError as exc:
                raise HTTPException(422, str(exc)) from exc
            except ValidationError as exc:
                raise HTTPException(422, str(exc)) from exc
            return view()

    if hooks.purge:
        purge = hooks.purge

        @router.post("/data/purge", dependencies=[Depends(authorize)])
        def purge_data(body: PurgeBody) -> dict[str, int]:
            return {"removed": purge(body.scope)}

    if database:

        @router.get("/resources/trends")
        def trends(range: Literal["1h", "6h", "24h", "7d", "30d"] = "1h") -> Trends:
            """Stored history. Only periods ModelDock was running are covered."""
            db = database()
            since = time.time() - TREND_SPANS[range]
            first = db.first_sample_time()
            return Trends(
                range=range,
                points=[
                    HistoryPoint.model_validate({k: v for k, v in p.items() if k != "n"})
                    for p in db.samples(since, 240)
                ],
                first_sample_at=datetime.fromtimestamp(first, timezone.utc) if first else None,
                interval_seconds=settings().persist_interval,
            )

        @router.get("/analytics")
        def analytics(
            range: Range = "24h",
            model: str | None = None,
            runtime: str | None = None,
            status: WorkloadStatus | None = None,
        ) -> Analytics:
            return compute(database(), range, model=model, runtime=runtime, status=status)

    return router
