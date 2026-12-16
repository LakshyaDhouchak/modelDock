"""Public SDK entry point."""

import asyncio
import threading
import webbrowser
from pathlib import Path
from types import TracebackType
from typing import Any, cast

from fastapi import FastAPI
from pydantic import ValidationError

from modeldock._version import __version__
from modeldock.adapters.base import AdapterRegistry, Capability, RuntimeAdapter
from modeldock.adapters.hardware import GpuProvider, HardwareRegistry
from modeldock.adapters.hardware.nvidia import NvidiaProvider
from modeldock.adapters.manager import RuntimeManager
from modeldock.adapters.runtimes import default_adapters
from modeldock.adapters.runtimes.http import HttpAdapter
from modeldock.adapters.runtimes.transformers import TransformersAdapter
from modeldock.analytics import Analytics, compute
from modeldock.analytics.service import Range
from modeldock.api.app import create_app
from modeldock.api.hooks import Hooks
from modeldock.api.protection import ProtectionStatus, protection_status
from modeldock.core import prefs
from modeldock.core.config import ResourcePolicy, Settings
from modeldock.core.errors import ConfigurationError
from modeldock.core.models import (
    ConnectionTest,
    DockStatus,
    Event,
    LogEntry,
    RuntimeInspection,
    RuntimeSnapshot,
    Workload,
    WorkloadStatus,
)
from modeldock.inventory.service import Inventory, InventoryEntry, ModelInventory
from modeldock.lifecycle.server import ServerLifecycle
from modeldock.policies.engine import Decision, PressureWatcher
from modeldock.resources.models import ResourceSnapshot
from modeldock.resources.monitor import ResourceMonitor
from modeldock.resources.recorder import HistoryRecorder
from modeldock.storage.database import Database
from modeldock.workloads.detection import WorkloadObserver, is_runtime_process
from modeldock.workloads.manager import WorkloadManager, WorkloadSession

LIVE_SETTINGS = (
    "monitoring_interval",
    "history_retention_days",
    "event_retention",
    "persist_interval",
    "process_limit",
    "capture_content",
    "environment_name",
)


class ModelDock:
    """The public entry point: configure, start the dashboard and use the local APIs."""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        resource_policy: ResourcePolicy | None = None,
        monitoring_interval: float | None = None,
        port: int | None = None,
        discover_runtimes: bool | None = None,
        data_dir: str | Path | None = None,
        dev_origins: tuple[str, ...] | None = None,
        capture_content: bool | None = None,
    ) -> None:
        overrides = {
            "resource_policy": resource_policy,
            "monitoring_interval": monitoring_interval,
            "port": port,
            "discover_runtimes": discover_runtimes,
            "data_dir": data_dir,
            "dev_origins": dev_origins,
            "capture_content": capture_content,
        }
        explicit = {k: v for k, v in overrides.items() if v is not None}
        given = settings.model_dump(include=settings.model_fields_set) if settings else {}
        folder = Path(str(explicit.get("data_dir") or given.get("data_dir") or Settings().data_dir))
        remembered, self._config_problem = prefs.load(folder)
        # Values you pass in code win over values remembered from the dashboard.
        merged = Settings().model_dump()
        merged.update(remembered)
        merged.update(given)
        merged.update(explicit)
        try:
            self.settings = Settings.model_validate(merged)
        except ValidationError as exc:
            raise ConfigurationError(str(exc)) from exc
        self._remembered = remembered
        self._registry = AdapterRegistry()
        self._defaults: set[str] = set()
        if self.settings.discover_runtimes:
            for adapter in default_adapters():
                self._registry.register(adapter)
                self._defaults.add(adapter.name)
            for name, endpoint in self.settings.runtime_endpoints.items():
                try:
                    self._http_adapter(name).set_endpoint(endpoint)
                except ConfigurationError as exc:
                    self._config_problem = self._config_problem or str(exc)
        self._runtimes = RuntimeManager(
            self._registry, self.emit_event, set(self.settings.disabled_runtimes)
        )
        self._runtimes.on_toggle = self._remember_toggles
        self._hardware = HardwareRegistry([NvidiaProvider()])
        self._monitor = ResourceMonitor(
            self.settings.data_dir,
            self.settings.monitoring_interval,
            self.settings.history_size,
            self.settings.process_limit,
            hardware=self._hardware,
        )
        self._monitor.keep = is_runtime_process
        self._workloads = WorkloadManager(
            self._database,
            lambda: self.settings.resource_policy,
            self._monitor.history,
            self._monitor.latest,
            lambda: self.settings.capture_content,
        )
        self._monitor.track = self._workloads.running_processes
        self._monitor.listeners.append(
            PressureWatcher(lambda: self.settings.resource_policy, self.emit_event).observe
        )
        self._monitor.listeners.append(
            HistoryRecorder(self._database, lambda: self.settings).observe
        )
        self._observer = WorkloadObserver(
            self._monitor.last,
            self._runtimes.activity,
            lambda: {pid for _, pid in self._workloads.running_processes() if pid is not None},
        )
        self._inventory = ModelInventory(self._runtimes, self.workloads, self.emit_event)
        self._lifecycle = ServerLifecycle()
        self._db: Database | None = None

    def initialize(self) -> None:
        """Create the data directory and database. Safe to call repeatedly."""
        self._database()

    def _database(self) -> Database:
        if self._db is None:
            db = Database(self.settings.data_dir, self.settings.event_retention)
            self._workloads.recover(db)
            self._db = db
            if db.recovered_from is not None:
                db.add_event(
                    "storage.recovered",
                    f"The database was damaged and was set aside as {db.recovered_from.name}",
                )
            if self._config_problem:
                db.add_event("config.invalid", self._config_problem)
                self._config_problem = None
        return self._db

    @property
    def url(self) -> str:
        return f"http://{self.settings.host}:{self.settings.port}"

    def _app(self) -> "FastAPI":
        hooks = Hooks(
            observer=self._observer,
            current_settings=lambda: self.settings,
            update_settings=lambda changes: self.update_settings(**changes),
            set_endpoint=self.set_runtime_endpoint,
            purge=self.purge_data,
        )
        return create_app(
            self.settings,
            self._registry,
            self._runtimes,
            self._monitor,
            self._inventory,
            self._workloads,
            self._database,
            self.configure_policy,
            hooks,
            __version__,
        )

    def start(self, *, block: bool = True, open_browser: bool = False) -> None:
        """Serve the dashboard. With block=False, return once it is listening."""
        self.initialize()
        app = self._app()
        if open_browser:  # after the socket is bound, so the page loads first time
            threading.Timer(0.8, webbrowser.open, args=(self.url,)).start()
        self._lifecycle.start(app, self.settings.host, self.settings.port, block)

    def stop(self) -> None:
        self._lifecycle.stop()

    def close(self) -> None:
        """Stop the server and close storage."""
        self.stop()
        self._monitor.stop()
        if self._db is not None:
            self._db.close()
            self._db = None

    def __enter__(self) -> "ModelDock":
        self.initialize()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()

    def resources(self) -> ResourceSnapshot:
        """Latest reading, or a fresh one when the server is not running."""
        return self._monitor.latest()

    def resource_history(self) -> list[ResourceSnapshot]:
        return self._monitor.history()

    def status(self) -> DockStatus:
        return DockStatus(
            state=self._lifecycle.state,
            url=self.url,
            data_dir=str(self.settings.data_dir),
            runtimes=self._registry.names(),
        )

    # adapters

    def register_adapter(self, adapter: RuntimeAdapter) -> None:
        """Add an adapter, or replace the built-in one with the same name."""
        self._registry.register(adapter, replace=adapter.name in self._defaults)
        self._defaults.discard(adapter.name)

    def register_hardware_provider(self, provider: GpuProvider) -> None:
        """Add a GPU telemetry provider, for example for another GPU vendor."""
        self._hardware.register(provider)

    def track_model(self, name: str, model: Any) -> None:
        """Show a Hugging Face Transformers model loaded in this process in the inventory."""
        adapter = self._registry.get("transformers")
        if not isinstance(adapter, TransformersAdapter):
            raise ConfigurationError("The transformers adapter has been replaced")
        adapter.track(name, model)

    def untrack_model(self, name: str) -> None:
        adapter = self._registry.get("transformers")
        if isinstance(adapter, TransformersAdapter):
            adapter.untrack(name)

    def _http_adapter(self, name: str) -> HttpAdapter:
        adapter = self._registry.get(name)
        if not isinstance(adapter, HttpAdapter):
            raise ConfigurationError(f"{name} has no endpoint to configure")
        return adapter

    # The runtime methods below are synchronous; do not call them inside a running event loop.
    def check_runtimes(self) -> list[RuntimeSnapshot]:
        return asyncio.run(self._runtimes.snapshots())

    def test_runtime(self, name: str) -> ConnectionTest:
        """Check one runtime now without changing its connection state."""
        return asyncio.run(self._runtimes.test(name))

    def inspect_runtime(self, name: str) -> RuntimeInspection:
        return asyncio.run(self._runtimes.inspect(name))

    def inventory(
        self, runtime: str | None = None, loaded: bool | None = None, search: str | None = None
    ) -> Inventory:
        return asyncio.run(self._inventory.list(runtime, loaded, search))

    def list_models(self) -> list[InventoryEntry]:
        return self.inventory().models

    def inspect_model(self, runtime: str, model: str) -> dict[str, Any]:
        return asyncio.run(self._inventory.details(runtime, model))

    def model_workloads(self, runtime: str, model: str) -> "list[Workload]":
        return self._inventory.workloads_for(runtime, model)

    def connect_runtime(self, name: str) -> RuntimeSnapshot:
        snapshot = asyncio.run(self._runtimes.connect(name))
        self.emit_event("runtime.enabled", name)
        return snapshot

    def disconnect_runtime(self, name: str) -> None:
        self._runtimes.disconnect(name)
        self.emit_event("runtime.disabled", name)

    def reconnect_runtime(self, name: str) -> RuntimeSnapshot:
        snapshot = asyncio.run(self._runtimes.reconnect(name))
        self.emit_event("runtime.reconnected", name)
        return snapshot

    def set_runtime_endpoint(self, name: str, endpoint: str) -> None:
        """Use another address on this machine for a runtime. Remembered across restarts."""
        adapter = self._http_adapter(name)
        adapter.set_endpoint(endpoint)
        self._runtimes.forget(name)
        endpoints = {**self.settings.runtime_endpoints, name: adapter.endpoint}
        self.settings = self.settings.model_copy(update={"runtime_endpoints": endpoints})
        self._remember(runtime_endpoints=endpoints)
        self.emit_event("config.changed", f"{name} endpoint set to {adapter.endpoint}")

    def load_model(self, runtime: str, model: str) -> InventoryEntry:
        return asyncio.run(self._inventory.change(runtime, model, Capability.LOAD_MODEL))

    def unload_model(self, runtime: str, model: str) -> InventoryEntry:
        return asyncio.run(self._inventory.change(runtime, model, Capability.UNLOAD_MODEL))

    # configuration

    def configure_policy(self, policy: ResourcePolicy, *, persist: bool = True) -> None:
        """Set the policy. It applies to the next admission check and is remembered."""
        self.settings = self.settings.model_copy(update={"resource_policy": policy})
        if persist:
            self._remember(resource_policy=policy.model_dump())
        self.emit_event("config.changed", "Resource policy updated")

    def update_settings(self, **changes: Any) -> Settings:
        """Change monitoring, retention or content-capture settings while running."""
        unknown = set(changes) - set(LIVE_SETTINGS)
        if unknown:
            raise ConfigurationError(f"Cannot change at runtime: {', '.join(sorted(unknown))}")
        try:
            new = Settings.model_validate({**self.settings.model_dump(), **changes})
        except ValidationError as exc:
            raise ConfigurationError(str(exc)) from exc
        self.settings = new
        self._monitor.set_interval(new.monitoring_interval)
        self._monitor.set_process_limit(new.process_limit)
        if self._db is not None:
            self._db.set_event_retention(new.event_retention)
        self._remember(**{k: getattr(new, k) for k in changes})
        if "capture_content" in changes:
            state = "enabled" if new.capture_content else "disabled"
            self.emit_event("config.changed", f"Content capture {state}")
        names = sorted(k for k in changes if k != "capture_content")
        if names:
            self.emit_event("config.changed", f"Settings updated: {', '.join(names)}")
        return new

    def purge_data(self, scope: str) -> int:
        """Delete stored data: history, events, content, logs or finished workloads."""
        removed = self._database().purge(scope)
        self.emit_event("data.purged", f"Deleted stored {scope} ({removed} rows)")
        return removed

    def _remember(self, **values: Any) -> None:
        self._remembered.update(values)
        prefs.save(
            self.settings.data_dir,
            {
                k: v.model_dump() if hasattr(v, "model_dump") else v
                for k, v in self._remembered.items()
            },
        )

    def _remember_toggles(self) -> None:
        names = self._runtimes.disabled()
        self.settings = self.settings.model_copy(update={"disabled_runtimes": tuple(names)})
        try:
            self._remember(disabled_runtimes=names)
        except ConfigurationError:  # a read-only data folder must not block connecting
            pass

    # protection and workloads

    def check_admission(
        self, ram_estimate: int | None = None, vram_estimate: int | None = None
    ) -> Decision:
        return self._workloads.check(ram_estimate, vram_estimate)

    def protection(self) -> ProtectionStatus:
        return protection_status(self._workloads, self._monitor)

    def register_workload(
        self,
        name: str,
        *,
        model: str | None = None,
        runtime: str | None = None,
        priority: int = 0,
        ram_estimate: int | None = None,
        vram_estimate: int | None = None,
        request_id: str | None = None,
        metadata: dict[str, str] | None = None,
    ) -> Workload:
        """Queue a workload that you start and finish yourself."""
        return self._workloads.register(
            name, model, runtime, priority, ram_estimate, vram_estimate, request_id, metadata
        )

    def workload(
        self,
        name: str,
        *,
        model: str | None = None,
        runtime: str | None = None,
        priority: int = 0,
        timeout: float | None = None,
        ram_estimate: int | None = None,
        vram_estimate: int | None = None,
        request_id: str | None = None,
        metadata: dict[str, str] | None = None,
    ) -> WorkloadSession:
        """Use with `with`: waits for a slot, then records the outcome. Blocks the thread."""
        workload = self._workloads.register(
            name, model, runtime, priority, ram_estimate, vram_estimate, request_id, metadata
        )
        return WorkloadSession(self._workloads, workload.id, timeout)

    def start_workload(self, workload_id: str) -> Workload:
        return self._workloads.start(workload_id)

    def finish_workload(
        self, workload_id: str, status: WorkloadStatus = WorkloadStatus.COMPLETED
    ) -> Workload:
        return self._workloads.finish(workload_id, status)

    def cancel_workload(self, workload_id: str) -> Workload:
        return self._workloads.cancel(workload_id)

    def workloads(self, status: WorkloadStatus | None = None) -> "list[Workload]":
        return self._workloads.list(status)

    def workload_logs(self, workload_id: str) -> "list[LogEntry]":
        return self._workloads.logs(workload_id)

    def emit_event(self, type: str, message: str) -> Event:
        """Persist an event. Do not put prompts or secrets in messages."""
        return self._database().add_event(type, message)

    def events(self, limit: int = 100) -> list[Event]:
        return self._database().events(max(0, limit))

    def analytics(
        self,
        range: str = "24h",
        *,
        model: str | None = None,
        runtime: str | None = None,
        status: WorkloadStatus | None = None,
    ) -> Analytics:
        """Statistics over stored workloads and resource history. Range: 1h 6h 24h 7d 30d all."""
        return compute(
            self._database(),
            cast(Range, range),
            model=model,
            runtime=runtime,
            status=status,
        )
