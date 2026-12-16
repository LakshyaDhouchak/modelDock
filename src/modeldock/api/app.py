"""FastAPI application factory."""

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from modeldock.adapters.base import AdapterRegistry
from modeldock.adapters.manager import RuntimeManager
from modeldock.api.events import event_router
from modeldock.api.hooks import Hooks
from modeldock.api.models import model_router
from modeldock.api.protection import protection_router
from modeldock.api.runtimes import runtime_router
from modeldock.api.system import system_router
from modeldock.api.workloads import workload_router
from modeldock.core.config import ResourcePolicy, Settings
from modeldock.core.errors import StorageError
from modeldock.inventory.service import ModelInventory
from modeldock.resources.models import ResourceSnapshot
from modeldock.resources.monitor import ResourceMonitor
from modeldock.security.local import allowed_origins, secure
from modeldock.security.token import create_token
from modeldock.storage.database import Database
from modeldock.workloads.manager import WorkloadManager

DIST = Path(__file__).parent.parent / "web" / "dist"


def create_app(
    settings: Settings,
    registry: AdapterRegistry,
    manager: RuntimeManager | None = None,
    monitor: ResourceMonitor | None = None,
    inventory: ModelInventory | None = None,
    workloads: WorkloadManager | None = None,
    database: Callable[[], Database] | None = None,
    configure: Callable[[ResourcePolicy], None] | None = None,
    hooks: Hooks | None = None,
    version: str = "0.0.0",
) -> FastAPI:
    runtimes = manager or RuntimeManager(registry)
    resources = monitor or ResourceMonitor(
        settings.data_dir,
        settings.monitoring_interval,
        settings.history_size,
        settings.process_limit,
    )
    hooks = hooks or Hooks()
    current = hooks.current_settings or (lambda: settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        resources.start()
        runtimes.start_watching()
        try:
            yield
        finally:
            await runtimes.stop_watching()
            resources.stop()

    app = FastAPI(title="ModelDock", docs_url=None, redoc_url=None, lifespan=lifespan)
    secure(app, settings)

    @app.exception_handler(StorageError)
    async def storage_failed(_: Request, __: StorageError) -> JSONResponse:
        return JSONResponse({"detail": "Storage unavailable"}, status_code=503)

    if database:
        app.include_router(event_router(database, resources, allowed_origins(settings)))

    @app.get("/api/health")
    async def health() -> dict[str, object]:
        return {"status": "ok", "version": version, "runtimes": registry.names()}

    token, authorize = create_token()
    app.include_router(runtime_router(runtimes, authorize, database, hooks))
    system = system_router(
        current, runtimes, resources, workloads, database, authorize, hooks, version
    )
    app.include_router(system)

    models = inventory or ModelInventory(runtimes, lambda: [], lambda *_: None)
    app.include_router(model_router(models, token, authorize))
    if workloads:
        app.include_router(
            workload_router(workloads, authorize, hooks.observer, resources, database)
        )
        app.include_router(protection_router(workloads, resources, authorize, configure))

    @app.get("/api/resources")
    def current_resources() -> ResourceSnapshot:
        return resources.latest()

    @app.get("/api/resources/history")
    def resource_history() -> list[ResourceSnapshot]:
        return resources.history()

    if DIST.is_dir():
        app.mount("/", StaticFiles(directory=DIST, html=True), name="web")
    return app
