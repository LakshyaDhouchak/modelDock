import asyncio
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pytest

from modeldock import ConfigurationError, ModelDock
from modeldock.adapters.base import Capability, RuntimeAdapter
from modeldock.adapters.runtimes import LlamaCppAdapter, VLLMAdapter
from modeldock.core.models import ConnectionState, ModelInfo, RuntimeHealth


class Flaky(RuntimeAdapter):
    name = "flaky"
    description = "test"
    capabilities = frozenset({Capability.LIST_MODELS})
    limitations = ("only lists models",)

    def __init__(self) -> None:
        self.up = True

    async def health(self) -> RuntimeHealth:
        state = ConnectionState.CONNECTED if self.up else ConnectionState.DISCONNECTED
        return RuntimeHealth(
            state=state,
            checked_at=datetime.now(timezone.utc),
            version="1",
            error=None if self.up else "down",
        )

    async def list_models(self) -> list[ModelInfo]:
        return [ModelInfo(name="m", runtime="flaky", loaded=True)]


def types(dock: ModelDock) -> list[str]:
    return [e.type for e in dock.events(50)]


def test_state_changes_become_events_but_unchanged_state_does_not(tmp_path: Path) -> None:
    adapter = Flaky()
    with ModelDock(data_dir=tmp_path, discover_runtimes=False) as dock:
        dock.register_adapter(adapter)
        manager = dock._runtimes
        asyncio.run(manager.check("flaky"))
        asyncio.run(manager.check("flaky"))
        adapter.up = False
        asyncio.run(manager.check("flaky"))
        adapter.up = True
        asyncio.run(manager.check("flaky"))
        assert types(dock).count("runtime.connected") == 2
        assert types(dock).count("runtime.disconnected") == 1


def test_runtime_never_installed_stays_quiet(tmp_path: Path) -> None:
    adapter = Flaky()
    adapter.up = False
    with ModelDock(data_dir=tmp_path, discover_runtimes=False) as dock:
        dock.register_adapter(adapter)
        asyncio.run(dock._runtimes.check("flaky"))
        assert "runtime.disconnected" not in types(dock)


def test_test_reconnect_inspect(tmp_path: Path) -> None:
    with ModelDock(data_dir=tmp_path, discover_runtimes=False) as dock:
        dock.register_adapter(Flaky())
        result = dock.test_runtime("flaky")
        assert result.ok and result.model_count == 1 and result.latency_ms is not None
        info = dock.inspect_runtime("flaky")
        assert [(c.name, c.supported) for c in info.capabilities] == [
            ("list_models", True),
            ("load_model", False),
            ("unload_model", False),
        ]
        assert info.limitations == ["only lists models"]
        dock.disconnect_runtime("flaky")
        assert dock.test_runtime("flaky").ok  # testing does not reconnect
        assert dock.check_runtimes()[0].enabled is False
        assert dock.reconnect_runtime("flaky").health is not None


def test_disconnected_runtimes_stay_disconnected_after_restart(tmp_path: Path) -> None:
    with ModelDock(data_dir=tmp_path, discover_runtimes=False) as dock:
        dock.register_adapter(Flaky())
        dock.disconnect_runtime("flaky")
    with ModelDock(data_dir=tmp_path, discover_runtimes=False) as again:
        again.register_adapter(Flaky())
        assert again._runtimes.disabled() == ["flaky"]


def test_endpoint_change_is_validated_and_remembered(tmp_path: Path) -> None:
    with ModelDock(data_dir=tmp_path) as dock:
        with pytest.raises(ConfigurationError):
            dock.set_runtime_endpoint("ollama", "http://example.com:11434")
        with pytest.raises(ConfigurationError):
            dock.set_runtime_endpoint("transformers", "http://127.0.0.1:1")
        dock.set_runtime_endpoint("ollama", "http://127.0.0.1:19999/")
    with ModelDock(data_dir=tmp_path) as again:
        assert again._registry.get("ollama").endpoint == "http://127.0.0.1:19999"  # type: ignore[attr-defined]


def test_activity_from_runtime_apis() -> None:
    metrics = (
        '# HELP x\nvllm:num_requests_running{model_name="m"} 2.0\n'
        'vllm:num_requests_waiting{model_name="m"} 1.0\nother 5\n'
    )
    vllm = VLLMAdapter(transport=httpx.MockTransport(lambda r: httpx.Response(200, text=metrics)))
    seen = asyncio.run(vllm.activity())
    assert seen and (seen.active_requests, seen.waiting_requests) == (2, 1)
    slots = [{"is_processing": True}, {"is_processing": False}, {"is_processing": True}]
    cpp = LlamaCppAdapter(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=slots)))
    seen = asyncio.run(cpp.activity())
    assert seen and seen.active_requests == 2
    off = VLLMAdapter(transport=httpx.MockTransport(lambda r: httpx.Response(404)))
    assert asyncio.run(off.activity()) is None
