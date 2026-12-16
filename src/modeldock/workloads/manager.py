"""Managed workloads: priority queue, lifecycle, logs and session metrics."""

import builtins
import os
import threading
import time
import uuid
from collections.abc import Callable
from datetime import datetime, timezone
from types import TracebackType

import psutil

from modeldock.core.config import ResourcePolicy
from modeldock.core.errors import (
    QueueFullError,
    ResourceRejectedError,
    WorkloadCancelled,
    WorkloadError,
)
from modeldock.core.models import LogEntry, Workload, WorkloadOrigin
from modeldock.core.models import WorkloadStatus as Status
from modeldock.core.redact import redact
from modeldock.policies.engine import Decision, evaluate
from modeldock.resources.models import ResourceSnapshot
from modeldock.storage.database import Database


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _owner(pid: int) -> str:
    return f"{pid}:{psutil.Process(pid).create_time()}"


def _alive(owner: str) -> bool:
    try:
        return _owner(int(owner.split(":")[0])) == owner
    except (ValueError, psutil.Error):
        return False


def _metadata(values: dict[str, str] | None) -> dict[str, str]:
    """A few short, redacted labels. Metadata is for tags, not for content."""
    if not values:
        return {}
    if len(values) > 20:
        raise WorkloadError("At most 20 metadata entries")
    return {redact(str(k))[:64]: redact(str(v))[:256] for k, v in values.items()}


class WorkloadManager:
    def __init__(
        self,
        database: Callable[[], Database],
        policy: Callable[[], ResourcePolicy],
        history: Callable[[], list[ResourceSnapshot]],
        snapshot: Callable[[], ResourceSnapshot],
        capture_content: Callable[[], bool] = lambda: False,
    ) -> None:
        self._capture_content = capture_content
        self._snapshot = snapshot
        self._cached: tuple[float, ResourceSnapshot] | None = None
        self._db = database
        self._policy = policy
        self._history = history
        self._cond = threading.Condition()
        self._live: dict[str, Workload] = {}  # unfinished workloads of this process
        self._waiting: set[str] = set()

    def owns(self, id_: str) -> bool:
        with self._cond:
            return id_ in self._live

    def policy(self) -> ResourcePolicy:
        return self._policy()

    def running_processes(self) -> list[tuple[str, int | None]]:
        """Running managed workloads, including those of other ModelDock processes."""
        found = []
        for w in self._db().workloads(Status.RUNNING):
            if w.owner and _alive(w.owner):
                found.append((w.id, w.pid))
        return found

    def check(self, ram_estimate: int | None = None, vram_estimate: int | None = None) -> Decision:
        """What would happen to a workload with these estimates right now."""
        with self._cond:
            if self._cached is None or time.monotonic() - self._cached[0] > 1:
                self._cached = (time.monotonic(), self._snapshot())
            active = [w for w in self._live.values() if w.status is Status.RUNNING]
            return evaluate(
                self._cached[1],
                self._policy(),
                running=len(active),
                ram_estimate=ram_estimate,
                vram_estimate=vram_estimate,
                reserved_ram=sum(w.ram_estimate_bytes or 0 for w in active),
                reserved_vram=sum(w.vram_estimate_bytes or 0 for w in active),
            )

    def _reject(self, name: str, decision: Decision) -> ResourceRejectedError:
        reason = "; ".join(decision.reasons)
        self._db().add_event("workload.rejected", f"{name}: {reason}")
        return ResourceRejectedError(reason)

    def recover(self, db: Database) -> None:
        """Fail workloads whose owning process no longer exists."""
        for w in db.workloads():
            if w.status in (Status.QUEUED, Status.RUNNING) and not _alive(w.owner or ""):
                db.save_workload(
                    w.model_copy(
                        update={
                            "status": Status.FAILED,
                            "finished_at": _now(),
                            "error": "Interrupted: the owning process ended",
                        }
                    )
                )

    def _count(self, status: Status) -> int:
        return sum(w.status is status for w in self._live.values())

    def register(
        self,
        name: str,
        model: str | None = None,
        runtime: str | None = None,
        priority: int = 0,
        ram_estimate: int | None = None,
        vram_estimate: int | None = None,
        request_id: str | None = None,
        metadata: dict[str, str] | None = None,
    ) -> Workload:
        if min(ram_estimate or 0, vram_estimate or 0) < 0:
            raise WorkloadError("Estimates cannot be negative")
        clean = _metadata(metadata)
        with self._cond:
            policy = self._policy()
            decision = self.check(ram_estimate, vram_estimate)
            if decision.action == "reject":
                raise self._reject(name, decision)
            queued = self._count(Status.QUEUED)
            slots_taken = self._count(Status.RUNNING) + queued
            must_wait = decision.action == "queue" or slots_taken >= policy.max_concurrent_workloads
            if must_wait and queued >= policy.max_queue_length:
                raise QueueFullError(f"Queue limit of {policy.max_queue_length} reached")
            workload = Workload(
                id=uuid.uuid4().hex,
                name=name,
                model=model,
                runtime=runtime,
                priority=priority,
                origin=WorkloadOrigin.MANAGED,
                status=Status.QUEUED,
                created_at=_now(),
                owner=_owner(os.getpid()),
                ram_estimate_bytes=ram_estimate,
                vram_estimate_bytes=vram_estimate,
                decision="; ".join(decision.reasons + decision.warnings) or None,
                request_id=redact(request_id)[:128] if request_id else None,
                metadata=clean,
            )
            self._save(workload)
            self._db().add_event("workload.queued", workload.name)
            return workload

    def _save(self, workload: Workload) -> None:
        self._db().save_workload(workload)
        self._live[workload.id] = workload

    def _require(self, id_: str) -> Workload:
        if id_ not in self._live:
            raise WorkloadError(f"No unfinished workload {id_} in this process")
        return self._live[id_]

    def update(self, id_: str, **changes: object) -> Workload:
        with self._cond:
            workload = self._require(id_).model_copy(update=changes)
            self._save(workload)
            return workload

    def _order(self, ids: builtins.set[str]) -> builtins.list[Workload]:
        order = [w for w in self._live.values() if w.id in ids]
        if self._policy().queue_order == "priority":
            order.sort(key=lambda w: -w.priority)  # stable: ties stay oldest first
        return order

    def start(self, id_: str) -> Workload:
        with self._cond:
            current = self._require(id_)
            if current.status is not Status.QUEUED:
                raise WorkloadError("Only queued workloads can start")
            if self._order(self._waiting | {id_})[0].id != id_:
                raise WorkloadError("Workloads ahead of this one are waiting")
            decision = self.check(current.ram_estimate_bytes, current.vram_estimate_bytes)
            if decision.action == "reject":
                raise self._reject(current.name, decision)
            if decision.action == "queue":
                raise WorkloadError("; ".join(decision.reasons))
            return self._run(id_, decision)

    def _run(self, id_: str, decision: Decision) -> Workload:
        """Mark an admitted workload as running. The caller holds the lock."""
        workload = self.update(
            id_,
            status=Status.RUNNING,
            started_at=_now(),
            decision="; ".join(decision.warnings) or None,
        )
        self._db().add_event("workload.started", workload.name)
        return workload

    def wait_and_start(self, id_: str, timeout: float | None) -> None:
        """Block until this is the highest-priority, oldest waiter and a slot is free."""
        deadline = None if timeout is None else time.monotonic() + timeout
        with self._cond:
            self._waiting.add(id_)
            try:
                while True:
                    if id_ not in self._live:
                        raise WorkloadCancelled("Cancelled while queued")
                    order = self._order(self._waiting)
                    if order[0].id == id_:  # no backfilling past a blocked head
                        current = self._live[id_]
                        decision = self.check(
                            current.ram_estimate_bytes, current.vram_estimate_bytes
                        )
                        if decision.action == "allow":
                            self._run(id_, decision)  # do not re-read telemetry
                            return
                        if decision.action == "reject":
                            raise self._reject(current.name, decision)
                        reason = "; ".join(decision.reasons)
                        if current.decision != reason:
                            self.update(id_, decision=reason)
                    if deadline is not None and time.monotonic() >= deadline:
                        self.finish(id_, Status.CANCELLED, "Queue wait timed out")
                        raise WorkloadError("Timed out waiting for a slot")
                    self._cond.wait(0.1)
            except BaseException:
                if id_ in self._live and self._live[id_].status is Status.QUEUED:
                    self.finish(id_, Status.CANCELLED)
                raise
            finally:
                self._waiting.discard(id_)
                self._cond.notify_all()

    def finish(self, id_: str, status: Status, error: str | None = None) -> Workload:
        if status not in (Status.COMPLETED, Status.FAILED, Status.CANCELLED):
            raise WorkloadError("Not a final status")
        with self._cond:
            current = self._require(id_)
            if current.status is Status.QUEUED and status is Status.COMPLETED:
                raise WorkloadError("A queued workload cannot complete")
            start = current.started_at
            samples = [s for s in self._history() if start and s.timestamp >= start]
            ram = [s.memory.percent for s in samples if s.memory]
            vram = [
                sum(g.vram_used_bytes for g in s.gpus if g.vram_used_bytes is not None)
                for s in samples
                if any(g.vram_used_bytes is not None for g in s.gpus)
            ]
            workload = self.update(
                id_,
                status=status,
                finished_at=_now(),
                error=error,
                system_peak_ram_percent=max(ram, default=None),
                system_peak_vram_bytes=max(vram, default=None),
            )
            del self._live[id_]
            self._db().add_event(f"workload.{status.value}", workload.name)
            self._cond.notify_all()
            return workload

    def cancel(self, id_: str) -> Workload:
        """Queued work stops now. Running code must cooperate."""
        with self._cond:
            if self._require(id_).status is Status.QUEUED:
                return self.finish(id_, Status.CANCELLED)
            workload = self.update(id_, cancel_requested=True)
            self._db().add_event("workload.cancel_requested", workload.name)
            return workload

    def cancel_requested(self, id_: str) -> bool:
        with self._cond:
            workload = self._live.get(id_)
            return workload is not None and workload.cancel_requested

    def log(self, id_: str, message: str, level: str = "info") -> None:
        self._db().add_log(id_, level, redact(message))

    def content_enabled(self) -> bool:
        return self._capture_content()

    def record_content(self, id_: str, label: str, text: str) -> bool:
        """Store prompt or response text, but only when capture was switched on."""
        if not self._capture_content():
            return False
        self._db().add_log(id_, "content", f"{label}: {redact(text)}")
        return True

    def list(self, status: Status | None = None) -> builtins.list[Workload]:
        return self._db().workloads(status)

    def get(self, id_: str) -> Workload:
        if workload := self._db().workload(id_):
            return workload
        raise WorkloadError(f"Unknown workload: {id_}")

    def logs(self, id_: str) -> builtins.list[LogEntry]:
        return self._db().logs(id_)


class WorkloadSession:
    """Context manager that queues, runs and records one workload."""

    def __init__(self, manager: WorkloadManager, id_: str, timeout: float | None) -> None:
        self._manager = manager
        self._timeout = timeout
        self.id = id_

    def __enter__(self) -> "WorkloadSession":
        self._manager.wait_and_start(self.id, self._timeout)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        if exc_type is None:
            self._manager.finish(self.id, Status.COMPLETED)
        elif issubclass(exc_type, WorkloadCancelled):
            self._manager.finish(self.id, Status.CANCELLED)
        else:
            # Exception text can contain prompts, so only the type is stored.
            self._manager.finish(self.id, Status.FAILED, exc_type.__name__)

    def check_cancelled(self) -> None:
        if self._manager.cancel_requested(self.id):
            raise WorkloadCancelled("Cancellation requested")

    def log(self, message: str, level: str = "info") -> None:
        self._manager.log(self.id, message, level)

    def first_token(self) -> None:
        workload = self._manager.get(self.id)
        if workload.ttft_seconds is None and workload.started_at:
            elapsed = (_now() - workload.started_at).total_seconds()
            self._manager.update(self.id, ttft_seconds=elapsed)

    def set_tokens(self, input_tokens: int, output_tokens: int) -> None:
        self._manager.update(self.id, input_tokens=input_tokens, output_tokens=output_tokens)

    def set_metadata(self, **labels: str) -> None:
        """Attach short labels such as a request ID or a dataset name. Not for prompts."""
        current = self._manager.get(self.id).metadata
        self._manager.update(self.id, metadata=_metadata({**current, **labels}))

    def record_content(self, prompt: str | None = None, response: str | None = None) -> bool:
        """Keep prompt or response text with this workload.

        Nothing is stored unless content capture is switched on in the settings. Returns
        whether anything was stored.
        """
        stored = False
        for label, text in (("prompt", prompt), ("response", response)):
            if text is not None:
                stored = self._manager.record_content(self.id, label, text) or stored
        return stored
