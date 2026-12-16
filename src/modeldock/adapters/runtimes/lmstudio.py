from typing import Any

from modeldock.adapters.base import Capability
from modeldock.adapters.runtimes.http import HttpAdapter
from modeldock.core.models import ModelInfo


class LMStudioAdapter(HttpAdapter):
    """Uses the native v1 REST API (LM Studio 0.4.0 or later)."""

    name = "lmstudio"
    default_endpoint = "http://127.0.0.1:1234"
    description = "LM Studio local server (native v1 REST API)"
    capabilities = frozenset(Capability)
    limitations = (
        "Needs LM Studio 0.4.0 or later with the local server running.",
        "LM Studio does not report requests in flight, so activity is inferred from its processes.",
    )

    async def _models(self) -> list[dict[str, Any]]:
        models: list[dict[str, Any]] = (await self._json("/api/v1/models"))["models"]
        return models

    async def list_models(self) -> list[ModelInfo]:
        return [
            ModelInfo(
                name=m["key"],
                runtime=self.name,
                parameter_size=m.get("params_string"),
                quantization=(m.get("quantization") or {}).get("name"),
                size_bytes=m.get("size_bytes"),
                family=m.get("architecture"),
                format=m.get("format"),
                context_length=next(
                    (
                        i.get("config", {}).get("context_length")
                        for i in m.get("loaded_instances", [])
                    ),
                    None,
                ),
                loaded=bool(m.get("loaded_instances")),
            )
            for m in await self._models()
        ]

    async def load_model(self, model: str) -> None:
        await self._request("POST", "/api/v1/models/load", {"model": model}, 300)

    async def unload_model(self, model: str) -> None:
        for entry in await self._models():
            if entry["key"] == model:
                for instance in entry.get("loaded_instances", []):
                    body = {"instance_id": instance["id"]}
                    await self._request("POST", "/api/v1/models/unload", body, 60)
