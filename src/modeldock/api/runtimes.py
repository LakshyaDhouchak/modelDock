"""Runtime connection routes. Every change needs the per-process token."""

from collections.abc import Callable

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from modeldock.adapters.manager import RuntimeManager
from modeldock.api.hooks import Hooks
from modeldock.core.errors import ConfigurationError, ModelDockError
from modeldock.core.models import ConnectionTest, RuntimeInspection, RuntimeSnapshot
from modeldock.storage.database import Database


class EndpointBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    endpoint: str = Field(min_length=1, max_length=200)


def runtime_router(
    runtimes: RuntimeManager,
    authorize: Callable[..., None],
    database: Callable[[], Database] | None,
    hooks: Hooks,
) -> APIRouter:
    router = APIRouter(prefix="/api/runtimes")

    def record(kind: str, name: str) -> None:
        if database:
            database().add_event(kind, name)

    def missing(exc: ModelDockError) -> HTTPException:
        return HTTPException(404, str(exc))

    @router.get("")
    async def list_runtimes(refresh: bool = False) -> list[RuntimeSnapshot]:
        """Cached health by default; `refresh` checks every runtime now."""
        return await runtimes.snapshots(refresh)

    @router.get("/{name}/inspect")
    async def inspect(name: str) -> RuntimeInspection:
        try:
            return await runtimes.inspect(name)
        except ModelDockError as exc:
            raise missing(exc) from exc

    @router.post("/{name}/connect", dependencies=[Depends(authorize)])
    async def connect(name: str) -> RuntimeSnapshot:
        try:
            snapshot = await runtimes.connect(name)
        except ModelDockError as exc:
            raise missing(exc) from exc
        record("runtime.enabled", name)
        return snapshot

    @router.post("/{name}/disconnect", dependencies=[Depends(authorize)])
    def disconnect(name: str) -> None:
        try:
            runtimes.disconnect(name)
        except ModelDockError as exc:
            raise missing(exc) from exc
        record("runtime.disabled", name)

    @router.post("/{name}/reconnect", dependencies=[Depends(authorize)])
    async def reconnect(name: str) -> RuntimeSnapshot:
        try:
            snapshot = await runtimes.reconnect(name)
        except ModelDockError as exc:
            raise missing(exc) from exc
        record("runtime.reconnected", name)
        return snapshot

    @router.post("/{name}/test", dependencies=[Depends(authorize)])
    async def test(name: str) -> ConnectionTest:
        try:
            return await runtimes.test(name)
        except ModelDockError as exc:
            raise missing(exc) from exc

    if hooks.set_endpoint:
        set_endpoint = hooks.set_endpoint

        @router.put("/{name}/endpoint", dependencies=[Depends(authorize)])
        async def endpoint(name: str, body: EndpointBody) -> RuntimeSnapshot:
            try:
                set_endpoint(name, body.endpoint)
            except ConfigurationError as exc:
                raise HTTPException(422, str(exc)) from exc
            except ModelDockError as exc:
                raise missing(exc) from exc
            return await runtimes.snapshot(name)

    return router
