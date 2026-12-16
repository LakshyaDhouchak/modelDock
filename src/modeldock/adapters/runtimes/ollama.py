from typing import Any

from modeldock.adapters.base import Capability
from modeldock.adapters.runtimes.http import HttpAdapter
from modeldock.core.models import ModelInfo


class OllamaAdapter(HttpAdapter):
    name = "ollama"
    default_endpoint = "http://127.0.0.1:11434"
    description = "Ollama local model server"
    capabilities = frozenset(Capability)
    limitations = (
        "Ollama does not report requests in flight, so activity is inferred from its processes.",
    )

    async def _version(self) -> str | None:
        return str((await self._json("/api/version"))["version"])

    async def list_models(self) -> list[ModelInfo]:
        tags = (await self._json("/api/tags"))["models"]
        running = {m["name"]: m for m in (await self._json("/api/ps"))["models"]}
        return [
            ModelInfo(
                name=m["name"],
                runtime=self.name,
                parameter_size=m.get("details", {}).get("parameter_size"),
                quantization=m.get("details", {}).get("quantization_level"),
                loaded=m["name"] in running,
                size_bytes=m.get("size"),
                family=m.get("details", {}).get("family"),
                format=m.get("details", {}).get("format"),
                context_length=running.get(m["name"], {}).get("context_length"),
                memory_bytes=running.get(m["name"], {}).get("size"),
                vram_bytes=running.get(m["name"], {}).get("size_vram"),
            )
            for m in tags
        ]

    async def model_details(self, model: str) -> dict[str, Any]:
        data = (await self._request("POST", "/api/show", {"model": model})).json()
        # Templates and system prompts are content, so they are not passed on.
        return {k: data[k] for k in ("details", "capabilities", "model_info") if k in data}

    async def load_model(self, model: str) -> None:
        await self._request("POST", "/api/generate", {"model": model, "stream": False}, 300)

    async def unload_model(self, model: str) -> None:
        body = {"model": model, "keep_alive": 0, "stream": False}
        await self._request("POST", "/api/generate", body, 60)
