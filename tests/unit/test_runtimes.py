import asyncio
from pathlib import Path

import httpx
import pytest

from modeldock import ConfigurationError, ModelDock, RuntimeOperationError
from modeldock.adapters.runtimes import LlamaCppAdapter, LMStudioAdapter, OllamaAdapter, VLLMAdapter


def fake(routes: dict[str, object]) -> httpx.MockTransport:
    return httpx.MockTransport(
        lambda r: (
            httpx.Response(200, json=routes[r.url.path])
            if r.url.path in routes
            else httpx.Response(404)
        )
    )


def test_parsing() -> None:
    ollama = OllamaAdapter(
        transport=fake(
            {
                "/api/tags": {"models": [{"name": "a"}]},
                "/api/ps": {"models": [{"name": "a", "size": 10, "size_vram": 4}]},
            }
        )
    )
    lm = LMStudioAdapter(
        transport=fake(
            {
                "/api/v1/models": {"models": [{"key": "b", "loaded_instances": []}]},
            }
        )
    )
    cpp = LlamaCppAdapter(
        transport=fake(
            {
                "/models": {"data": [{"id": "c", "status": {"value": "unloaded"}}]},
            }
        )
    )
    vllm = VLLMAdapter(transport=fake({"/v1/models": {"data": [{"id": "d"}]}}))
    results = [asyncio.run(x.list_models())[0] for x in (ollama, lm, cpp, vllm)]
    assert [m.loaded for m in results] == [True, False, False, True]
    assert results[0].vram_bytes == 4
    assert "load_model" in cpp.capabilities


def test_failures_are_isolated(tmp_path: Path) -> None:
    dock = ModelDock(data_dir=tmp_path)
    dock.register_adapter(OllamaAdapter(transport=fake({})))
    dock.register_adapter(
        VLLMAdapter(
            transport=fake(
                {
                    "/version": {"version": "x"},
                    "/v1/models": {"data": [{"id": "d"}]},
                }
            )
        )
    )
    for name in ("llama.cpp", "lmstudio"):
        dock.disconnect_runtime(name)
    assert [m.name for m in dock.list_models()] == ["d"]
    states = {s.name: s.health.state.value for s in dock.check_runtimes() if s.health}
    assert states["ollama"] == "error"
    assert states["vllm"] == "connected"
    with pytest.raises(RuntimeOperationError):
        dock.load_model("vllm", "d")
    dock.close()


def test_remote_endpoint_rejected() -> None:
    with pytest.raises(ConfigurationError):
        OllamaAdapter("http://192.168.1.5:11434")
