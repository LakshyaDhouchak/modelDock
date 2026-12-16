import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from modeldock import ModelDock, ModelNotFoundError
from modeldock.adapters.base import AdapterRegistry
from modeldock.adapters.manager import RuntimeManager
from modeldock.adapters.runtimes import OllamaAdapter
from modeldock.api.app import create_app
from modeldock.inventory.service import ModelInventory


def fake_ollama() -> OllamaAdapter:
    loaded: set[str] = set()

    def handle(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/api/generate":
            body = json.loads(request.content)
            (loaded.discard if body.get("keep_alive") == 0 else loaded.add)(body["model"])
            return httpx.Response(200, json={})
        if path == "/api/show":
            return httpx.Response(200, json={"capabilities": ["completion"], "system": "secret"})
        names = ["a"] if path == "/api/tags" else sorted(loaded)
        return httpx.Response(200, json={"models": [{"name": n, "size": 5} for n in names]})

    return OllamaAdapter(transport=httpx.MockTransport(handle))


def test_load_and_unload(tmp_path: Path) -> None:
    with ModelDock(data_dir=tmp_path, discover_runtimes=False) as dock:
        dock.register_adapter(fake_ollama())
        assert dock.load_model("ollama", "a").loaded is True
        entry = dock.unload_model("ollama", "a")
        assert entry.loaded is False and entry.last_seen_loaded
        assert dock.inspect_model("ollama", "a") == {"capabilities": ["completion"]}
        assert [e.type for e in dock.events()] == ["model.unloaded", "model.loaded"]
        with pytest.raises(ModelNotFoundError):
            dock.load_model("ollama", "missing")


def test_http_operations_need_token() -> None:
    registry = AdapterRegistry()
    registry.register(fake_ollama())
    inventory = ModelInventory(RuntimeManager(registry), lambda: [], lambda *_: None)
    app = create_app(ModelDock().settings, registry, inventory=inventory)
    client = TestClient(app, base_url="http://127.0.0.1:8765")
    ref = {"runtime": "ollama", "model": "a"}
    assert client.post("/api/models/load", json=ref).status_code == 403
    token = client.get("/api/session").json()["token"]
    headers = {"x-modeldock-token": token}
    assert client.post("/api/models/load", json=ref, headers=headers).json()["loaded"] is True
    bad = {"runtime": "ollama", "model": "zzz"}
    assert client.post("/api/models/load", json=bad, headers=headers).status_code == 404
