"""In-process adapter: it sees only models that your Python code registers."""

from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
from typing import Any

from modeldock.adapters.base import Capability, RuntimeAdapter
from modeldock.core.models import ConnectionState, ModelInfo, RuntimeHealth


class TransformersAdapter(RuntimeAdapter):
    name = "transformers"
    description = "Hugging Face Transformers models loaded in this Python process"
    limitations = (
        "Only models you register with dock.track_model() are visible; "
        "ModelDock cannot load or unload them.",
    )
    capabilities = frozenset({Capability.LIST_MODELS})

    def __init__(self) -> None:
        self._models: dict[str, Any] = {}

    def track(self, name: str, model: Any) -> None:
        self._models[name] = model

    def untrack(self, name: str) -> None:
        self._models.pop(name, None)

    async def health(self) -> RuntimeHealth:
        now = datetime.now(timezone.utc)
        try:
            found = version("transformers")
        except PackageNotFoundError:
            return RuntimeHealth(
                state=ConnectionState.DISCONNECTED,
                checked_at=now,
                error="transformers is not installed",
            )
        return RuntimeHealth(state=ConnectionState.CONNECTED, checked_at=now, version=found)

    async def list_models(self) -> list[ModelInfo]:
        result = []
        for name, model in self._models.items():
            footprint = getattr(model, "get_memory_footprint", None)
            result.append(
                ModelInfo(
                    name=name,
                    runtime=self.name,
                    loaded=True,
                    memory_bytes=int(footprint()) if callable(footprint) else None,
                )
            )
        return result
