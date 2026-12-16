"""Connection management with per-adapter failure isolation and background health checks."""

import asyncio
import logging
import time
from collections.abc import Callable
from datetime import datetime, timezone

from modeldock.adapters.base import AdapterRegistry, Capability, RuntimeAdapter
from modeldock.core.errors import RuntimeOperationError
from modeldock.core.models import (
    CapabilityInfo,
    ConnectionState,
    ConnectionTest,
    RuntimeActivity,
    RuntimeHealth,
    RuntimeInspection,
    RuntimeSnapshot,
)

CHECK_TIMEOUT = 8.0
WATCH_SECONDS = 5.0
CAPABILITY_NOTES = {
    Capability.LIST_MODELS: "List the models this runtime can serve",
    Capability.LOAD_MODEL: "Load a model into memory through the runtime's own API",
    Capability.UNLOAD_MODEL: "Unload a model from memory through the runtime's own API",
}


class RuntimeManager:
    def __init__(
        self,
        registry: AdapterRegistry,
        emit: Callable[[str, str], object] | None = None,
        disabled: set[str] | None = None,
    ) -> None:
        self.registry = registry
        self._emit = emit
        self._disabled: set[str] = set(disabled or ())
        self._health: dict[str, RuntimeHealth] = {}
        self._models: dict[str, int | None] = {}
        self._latency: dict[str, float | None] = {}
        self._activity: dict[str, RuntimeActivity | None] = {}
        self._seen_state: dict[str, ConnectionState] = {}
        self._task: asyncio.Task[None] | None = None
        self.on_toggle: Callable[[], None] | None = None  # called after connect or disconnect

    # state

    def disabled(self) -> list[str]:
        return sorted(self._disabled)

    def enabled(self) -> list[str]:
        return [n for n in self.registry.names() if n not in self._disabled]

    def activity(self) -> dict[str, RuntimeActivity]:
        return {
            k: v for k, v in self._activity.items() if v is not None and k not in self._disabled
        }

    def cached_health(self) -> dict[str, RuntimeHealth]:
        return {k: v for k, v in self._health.items() if k not in self._disabled}

    # checking

    async def _probe(self, adapter: RuntimeAdapter) -> tuple[RuntimeHealth, int | None, float]:
        started = time.perf_counter()
        try:
            health = await asyncio.wait_for(adapter.health(), CHECK_TIMEOUT)
        except Exception as exc:  # a broken adapter must never break ModelDock
            health = RuntimeHealth(
                state=ConnectionState.ERROR,
                checked_at=datetime.now(timezone.utc),
                error=str(exc) or exc.__class__.__name__,
            )
        latency = (time.perf_counter() - started) * 1000
        count: int | None = None
        if health.state is ConnectionState.CONNECTED:
            try:
                count = len(await asyncio.wait_for(adapter.list_models(), CHECK_TIMEOUT))
            except Exception as exc:  # reported through health
                health = health.model_copy(
                    update={"state": ConnectionState.ERROR, "error": str(exc)}
                )
        return health, count, latency

    async def check(self, name: str) -> RuntimeHealth:
        """Refresh one runtime's cached health and report state changes as events."""
        adapter = self.registry.get(name)
        health, count, latency = await self._probe(adapter)
        self._health[name], self._models[name] = health, count
        self._latency[name] = latency
        if health.state is ConnectionState.CONNECTED:
            try:
                self._activity[name] = await asyncio.wait_for(adapter.activity(), CHECK_TIMEOUT)
            except Exception:  # activity is optional
                self._activity[name] = None
        else:
            self._activity[name] = None
        self._announce(name, health)
        return health

    def _announce(self, name: str, health: RuntimeHealth) -> None:
        before = self._seen_state.get(name)
        self._seen_state[name] = health.state
        if self._emit is None or before is health.state:
            return
        if health.state is ConnectionState.CONNECTED:
            self._emit("runtime.connected", f"{name} is reachable")
        elif before is not None or health.state is ConnectionState.ERROR:
            what = "unreachable" if health.state is ConnectionState.DISCONNECTED else "failing"
            self._emit("runtime.disconnected", f"{name} is {what}: {health.error or 'no detail'}")

    async def snapshot(self, name: str, refresh: bool = True) -> RuntimeSnapshot:
        adapter = self.registry.get(name)
        enabled = name not in self._disabled
        if enabled and (refresh or name not in self._health):
            await self.check(name)
        return RuntimeSnapshot(
            name=name,
            enabled=enabled,
            endpoint=getattr(adapter, "endpoint", None),
            capabilities=sorted(c.value for c in adapter.capabilities),
            health=self._health.get(name) if enabled else None,
            model_count=self._models.get(name) if enabled else None,
            latency_ms=self._latency.get(name) if enabled else None,
            activity=self._activity.get(name) if enabled else None,
            description=adapter.description,
        )

    async def snapshots(self, refresh: bool = True) -> list[RuntimeSnapshot]:
        return list(
            await asyncio.gather(*(self.snapshot(n, refresh) for n in self.registry.names()))
        )

    async def test(self, name: str) -> ConnectionTest:
        """A fresh, read-only check. Works whether or not the runtime is connected."""
        adapter = self.registry.get(name)
        health, count, latency = await self._probe(adapter)
        ok = health.state is ConnectionState.CONNECTED
        return ConnectionTest(
            runtime=name,
            ok=ok,
            state=health.state,
            checked_at=health.checked_at,
            latency_ms=round(latency, 1),
            version=health.version,
            model_count=count,
            error=health.error,
            endpoint=getattr(adapter, "endpoint", None),
        )

    async def inspect(self, name: str) -> RuntimeInspection:
        adapter = self.registry.get(name)
        if name not in self._disabled:
            try:
                await asyncio.wait_for(adapter.list_models(), CHECK_TIMEOUT)  # mode-dependent
            except Exception:  # capabilities then stay as last known
                logging.getLogger(__name__).debug("inspect: list_models failed", exc_info=True)
        health = self._health.get(name)
        return RuntimeInspection(
            name=name,
            description=adapter.description,
            endpoint=getattr(adapter, "endpoint", None),
            enabled=name not in self._disabled,
            version=health.version if health else None,
            capabilities=[
                CapabilityInfo(
                    name=c.value, supported=c in adapter.capabilities, note=CAPABILITY_NOTES[c]
                )
                for c in Capability
            ],
            limitations=list(adapter.limitations),
            health=health,
        )

    # control

    async def connect(self, name: str) -> RuntimeSnapshot:
        self.registry.get(name)
        self._disabled.discard(name)
        self._toggled()
        return await self.snapshot(name)

    def disconnect(self, name: str) -> None:
        self.registry.get(name)
        self._disabled.add(name)
        self.forget(name)
        self._toggled()

    def forget(self, name: str) -> None:
        """Drop cached readings so the next check starts from nothing."""
        for cache in (self._health, self._models, self._latency, self._activity, self._seen_state):
            cache.pop(name, None)

    def _toggled(self) -> None:
        if self.on_toggle:
            self.on_toggle()

    async def reconnect(self, name: str) -> RuntimeSnapshot:
        """Drop what is known about the runtime and check it again."""
        self.disconnect(name)
        return await self.connect(name)

    async def change_model(self, runtime: str, model: str, capability: Capability) -> None:
        adapter: RuntimeAdapter = self.registry.get(runtime)
        if runtime in self._disabled:
            raise RuntimeOperationError(f"{runtime} is disconnected")
        await adapter.list_models()  # refreshes mode-dependent capabilities
        if capability not in adapter.capabilities:
            raise RuntimeOperationError(f"{runtime} does not support {capability.value}")
        if capability is Capability.LOAD_MODEL:
            await adapter.load_model(model)
        else:
            await adapter.unload_model(model)

    # background watching

    def start_watching(self, interval: float = WATCH_SECONDS) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.get_running_loop().create_task(self._watch(interval))

    async def stop_watching(self) -> None:
        task, self._task = self._task, None
        if task is not None:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    async def _watch(self, interval: float) -> None:
        while True:
            names = self.enabled()
            # Each runtime is checked on its own; one slow or failing runtime delays no other.
            await asyncio.gather(*(self._safe_check(n) for n in names))
            await asyncio.sleep(interval)

    async def _safe_check(self, name: str) -> None:
        try:
            await self.check(name)
        except RuntimeOperationError:  # removed while checking
            pass
        except Exception:
            logging.getLogger(__name__).exception("Health check failed for %s", name)
