"""Combines runtime model lists with what ModelDock itself has observed."""

import asyncio
import builtins
import threading
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel

from modeldock.adapters.base import Capability
from modeldock.adapters.manager import RuntimeManager
from modeldock.core.errors import ModelNotFoundError, RuntimeOperationError
from modeldock.core.models import ModelInfo, Workload, WorkloadStatus


class InventoryEntry(ModelInfo):
    operations: list[str] = []
    active_workloads: int = 0
    last_seen_loaded: datetime | None = None  # observed by this process
    last_used_at: datetime | None = None  # latest managed workload that named this model


class Inventory(BaseModel):
    models: list[InventoryEntry]
    errors: dict[str, str]


class ModelInventory:
    def __init__(
        self,
        runtimes: RuntimeManager,
        workloads: Callable[[], list[Workload]],
        emit: Callable[[str, str], object],
    ) -> None:
        self._runtimes = runtimes
        self._workloads = workloads
        self._emit = emit
        self._seen: dict[tuple[str, str], datetime] = {}
        self._busy: set[tuple[str, str]] = set()
        self._lock = threading.Lock()

    async def list(
        self, runtime: str | None = None, loaded: bool | None = None, search: str | None = None
    ) -> Inventory:
        names = [n for n in self._runtimes.enabled() if runtime in (None, n)]
        adapters = [self._runtimes.registry.get(n) for n in names]
        results = await asyncio.gather(*(a.list_models() for a in adapters), return_exceptions=True)
        workloads = self._workloads()
        now = datetime.now(timezone.utc)
        entries: list[InventoryEntry] = []
        errors: dict[str, str] = {}
        for adapter, result in zip(adapters, results, strict=True):
            if isinstance(result, BaseException):
                errors[adapter.name] = str(result)
                continue
            operations = sorted(
                c.value for c in adapter.capabilities if c is not Capability.LIST_MODELS
            )
            for model in result:
                key = (adapter.name, model.name)
                if model.loaded:
                    self._seen[key] = now
                entry = InventoryEntry(
                    **model.model_dump(),
                    operations=operations,
                    active_workloads=sum(
                        w.status is WorkloadStatus.RUNNING and (w.runtime, w.model) == key
                        for w in workloads
                    ),
                    last_seen_loaded=self._seen.get(key),
                    last_used_at=max(
                        (
                            t
                            for w in workloads
                            if (w.runtime, w.model) == key
                            and (t := w.finished_at or w.started_at or w.created_at)
                        ),
                        default=None,
                    ),
                )
                if loaded is not None and entry.loaded is not loaded:
                    continue
                if search and search.lower() not in entry.name.lower():
                    continue
                entries.append(entry)
        return Inventory(models=entries, errors=errors)

    async def get(self, runtime: str, model: str) -> InventoryEntry:
        self._runtimes.registry.get(runtime)
        inventory = await self.list(runtime)
        for entry in inventory.models:
            if entry.name == model:
                return entry
        if runtime in inventory.errors:
            raise RuntimeOperationError(inventory.errors[runtime])
        raise ModelNotFoundError(f"{runtime} has no available model named {model}")

    async def details(self, runtime: str, model: str) -> dict[str, Any]:
        await self.get(runtime, model)
        return await self._runtimes.registry.get(runtime).model_details(model)

    def workloads_for(self, runtime: str, model: str) -> builtins.list[Workload]:
        return [w for w in self._workloads() if (w.runtime, w.model) == (runtime, model)]

    async def change(self, runtime: str, model: str, capability: Capability) -> InventoryEntry:
        """Run one operation, then report the state the runtime actually shows."""
        await self.get(runtime, model)
        key = (runtime, model)
        with self._lock:
            if key in self._busy:
                raise RuntimeOperationError(f"An operation on {model} is already in progress")
            self._busy.add(key)
        load = capability is Capability.LOAD_MODEL
        try:
            await self._runtimes.change_model(runtime, model, capability)
            entry = await self.get(runtime, model)
        except RuntimeOperationError as exc:
            self._emit("model.operation_failed", str(exc))
            raise
        finally:
            with self._lock:
                self._busy.discard(key)
        if entry.loaded is load:
            event = "model.loaded" if load else "model.unloaded"
        else:
            event = "model.load_requested" if load else "model.unload_requested"
        self._emit(event, f"{runtime}: {model}")
        return entry
