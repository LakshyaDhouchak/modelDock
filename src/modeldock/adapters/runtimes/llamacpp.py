from modeldock.adapters.base import Capability
from modeldock.adapters.runtimes.http import HttpAdapter
from modeldock.core.models import ModelInfo, RuntimeActivity


class LlamaCppAdapter(HttpAdapter):
    """Load and unload are offered only when the server is in router mode."""

    name = "llama.cpp"
    default_endpoint = "http://127.0.0.1:8080"
    description = "llama.cpp llama-server"
    capabilities = frozenset({Capability.LIST_MODELS})
    limitations = (
        "Loading and unloading work only when llama-server runs in router mode.",
        "Activity needs the /slots endpoint, which can be disabled.",
    )

    async def activity(self) -> RuntimeActivity | None:
        try:
            slots = (await self._request("GET", "/slots")).json()
        except Exception:  # the endpoint can be disabled; activity is then unknown
            return None
        if not isinstance(slots, list):
            return None
        busy = sum(1 for s in slots if isinstance(s, dict) and s.get("is_processing"))
        return RuntimeActivity(active_requests=busy, source="llama.cpp /slots")

    async def _version(self) -> str | None:
        await self._request("GET", "/health")
        await self.list_models()
        build = (await self._json("/props")).get("build_info")
        return str(build) if build else None

    async def list_models(self) -> list[ModelInfo]:
        data = (await self._json("/models"))["data"]
        router = any("status" in m for m in data)
        self.capabilities = frozenset(Capability) if router else frozenset({Capability.LIST_MODELS})
        models = []
        for m in data:
            status = m.get("status", "loaded")
            value = status.get("value") if isinstance(status, dict) else status
            models.append(ModelInfo(name=m["id"], runtime=self.name, loaded=value == "loaded"))
        return models

    async def load_model(self, model: str) -> None:
        await self._request("POST", "/models/load", {"model": model}, 300)

    async def unload_model(self, model: str) -> None:
        await self._request("POST", "/models/unload", {"model": model}, 60)
