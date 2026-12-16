"""Adapter contracts and registry."""

from abc import ABC, abstractmethod
from enum import Enum
from typing import Any

from modeldock.core.errors import RuntimeOperationError
from modeldock.core.models import ModelInfo, RuntimeActivity, RuntimeHealth


class Capability(str, Enum):
    LIST_MODELS = "list_models"
    LOAD_MODEL = "load_model"
    UNLOAD_MODEL = "unload_model"


class RuntimeAdapter(ABC):
    name: str
    description: str = ""
    capabilities: frozenset[Capability] = frozenset()
    # Why a capability is unavailable, shown when the runtime is inspected.
    limitations: tuple[str, ...] = ()

    @abstractmethod
    async def health(self) -> RuntimeHealth: ...

    @abstractmethod
    async def list_models(self) -> list[ModelInfo]: ...

    async def activity(self) -> RuntimeActivity | None:
        """Requests in flight, if the runtime reports them. None when it cannot say."""
        return None

    async def model_details(self, model: str) -> dict[str, Any]:
        """Extra metadata; empty when the runtime offers none."""
        return {}

    async def load_model(self, model: str) -> None:
        raise RuntimeOperationError(f"{self.name} does not support loading models")

    async def unload_model(self, model: str) -> None:
        raise RuntimeOperationError(f"{self.name} does not support unloading models")


class AdapterRegistry:
    def __init__(self) -> None:
        self._adapters: dict[str, RuntimeAdapter] = {}

    def register(self, adapter: RuntimeAdapter, *, replace: bool = False) -> None:
        if adapter.name in self._adapters and not replace:
            raise ValueError(f"Adapter already registered: {adapter.name}")
        self._adapters[adapter.name] = adapter

    def get(self, name: str) -> RuntimeAdapter:
        try:
            return self._adapters[name]
        except KeyError:
            raise RuntimeOperationError(f"Unknown runtime: {name}") from None

    def names(self) -> list[str]:
        return sorted(self._adapters)
