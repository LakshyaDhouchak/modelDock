import re

from modeldock.adapters.base import Capability
from modeldock.adapters.runtimes.http import HttpAdapter
from modeldock.core.models import ModelInfo, RuntimeActivity

METRIC = re.compile(r"^vllm:num_requests_(running|waiting)(?:\{[^}]*\})?\s+([0-9.eE+-]+)\s*$")


class VLLMAdapter(HttpAdapter):
    name = "vllm"
    default_endpoint = "http://127.0.0.1:8000"
    description = "vLLM OpenAI-compatible server"
    capabilities = frozenset({Capability.LIST_MODELS})
    limitations = (
        "vLLM serves the model it was started with; it cannot load or unload models at runtime.",
    )

    async def _version(self) -> str | None:
        version = str((await self._json("/version"))["version"])
        await self.list_models()
        return version

    async def list_models(self) -> list[ModelInfo]:
        data = (await self._json("/v1/models"))["data"]
        return [
            ModelInfo(
                name=m["id"], runtime=self.name, loaded=True, context_length=m.get("max_model_len")
            )
            for m in data
        ]

    async def activity(self) -> RuntimeActivity | None:
        try:
            text = await self._text("/metrics")
        except Exception:  # metrics can be disabled; activity is then unknown
            return None
        found: dict[str, float] = {}
        for line in text.splitlines():
            match = METRIC.match(line)
            if match:
                found[match[1]] = found.get(match[1], 0.0) + float(match[2])
        if not found:
            return None
        return RuntimeActivity(
            active_requests=int(found.get("running", 0)),
            waiting_requests=int(found.get("waiting", 0)),
            source="vllm /metrics",
        )
