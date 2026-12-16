"""Model routes. State changes require the per-process token."""

from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from modeldock.adapters.base import Capability
from modeldock.core.errors import ModelNotFoundError, RuntimeOperationError
from modeldock.core.models import Workload
from modeldock.inventory.service import Inventory, InventoryEntry, ModelInventory


class ModelRef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    runtime: str = Field(min_length=1, max_length=64)
    model: str = Field(min_length=1, max_length=512)


def _http_error(exc: RuntimeOperationError) -> HTTPException:
    return HTTPException(404 if isinstance(exc, ModelNotFoundError) else 409, str(exc))


def model_router(
    inventory: ModelInventory, token: str, authorize: Callable[..., None]
) -> APIRouter:
    router = APIRouter(prefix="/api")

    @router.get("/session")
    def session() -> dict[str, str]:
        return {"token": token}

    @router.get("/models")
    async def models(
        runtime: str | None = None, loaded: bool | None = None, q: str | None = None
    ) -> Inventory:
        return await inventory.list(runtime, loaded, q)

    @router.get("/models/details")
    async def details(runtime: str, model: str) -> dict[str, Any]:
        try:
            return await inventory.details(runtime, model)
        except RuntimeOperationError as exc:
            raise _http_error(exc) from exc

    @router.get("/models/workloads")
    def workloads(runtime: str, model: str) -> list[Workload]:
        return inventory.workloads_for(runtime, model)

    async def change(ref: ModelRef, capability: Capability) -> InventoryEntry:
        try:
            return await inventory.change(ref.runtime, ref.model, capability)
        except RuntimeOperationError as exc:
            raise _http_error(exc) from exc

    @router.post("/models/load", dependencies=[Depends(authorize)])
    async def load(ref: ModelRef) -> InventoryEntry:
        return await change(ref, Capability.LOAD_MODEL)

    @router.post("/models/unload", dependencies=[Depends(authorize)])
    async def unload(ref: ModelRef) -> InventoryEntry:
        return await change(ref, Capability.UNLOAD_MODEL)

    return router
