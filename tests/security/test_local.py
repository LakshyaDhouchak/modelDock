from fastapi.testclient import TestClient

from modeldock import Settings
from modeldock.adapters.base import AdapterRegistry
from modeldock.api.app import create_app


def test_host_and_origin_checks() -> None:
    client = TestClient(create_app(Settings(), AdapterRegistry()), base_url="http://127.0.0.1:8765")
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/health", headers={"host": "evil.test"}).status_code == 400
    assert client.get("/api/health", headers={"origin": "http://evil.test"}).status_code == 403
