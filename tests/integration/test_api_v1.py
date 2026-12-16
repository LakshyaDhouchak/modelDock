from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from modeldock import ModelDock
from modeldock.adapters.base import Capability, RuntimeAdapter
from modeldock.core.models import ConnectionState, RuntimeHealth


class Quiet(RuntimeAdapter):
    name = "quiet"
    capabilities = frozenset({Capability.LIST_MODELS})

    async def health(self) -> RuntimeHealth:
        return RuntimeHealth(state=ConnectionState.CONNECTED, checked_at=datetime.now(timezone.utc))

    async def list_models(self) -> list:  # type: ignore[type-arg]
        return []


@pytest.fixture
def stack(tmp_path: Path) -> Iterator[tuple[ModelDock, TestClient, dict[str, str]]]:
    with ModelDock(data_dir=tmp_path) as dock:
        dock.register_adapter(Quiet())
        client = TestClient(dock._app(), base_url="http://127.0.0.1:8765")
        headers = {"X-ModelDock-Token": client.get("/api/session").json()["token"]}
        yield dock, client, headers


def test_overview_reports_status_and_telemetry(stack) -> None:  # type: ignore[no-untyped-def]
    dock, client, _ = stack
    dock._monitor.sample()
    body = client.get("/api/overview").json()
    assert body["status"] in {"healthy", "attention", "starting"}
    assert body["telemetry"]["last_sample_at"] is not None
    assert body["counts"]["runtimes_total"] >= 1
    assert body["environment"]["version"] == "1.0.0" and body["storage_ok"] is True


def test_settings_need_token_validate_and_apply(stack) -> None:  # type: ignore[no-untyped-def]
    dock, client, headers = stack
    assert client.put("/api/settings", json={"process_limit": 5}).status_code == 403
    assert (
        client.put("/api/settings", json={"process_limit": 5}, headers=headers).json()[
            "process_limit"
        ]
        == 5
    )
    assert dock._monitor._limit == 5
    assert (
        client.put("/api/settings", json={"monitoring_interval": 0}, headers=headers).status_code
        == 422
    )
    assert client.put("/api/settings", json={"host": "0.0.0.0"}, headers=headers).status_code == 422
    assert client.put("/api/settings", json={"capture_content": True}, headers=headers).json()[
        "capture_content"
    ]


def test_purge_endpoint(stack) -> None:  # type: ignore[no-untyped-def]
    dock, client, headers = stack
    dock._database().add_sample(1.0, {"cpu": 1.0})
    assert client.post("/api/data/purge", json={"scope": "history"}).status_code == 403
    assert client.post("/api/data/purge", json={"scope": "history"}, headers=headers).json() == {
        "removed": 1
    }
    assert (
        client.post("/api/data/purge", json={"scope": "disk"}, headers=headers).status_code == 422
    )


def test_runtime_routes(stack) -> None:  # type: ignore[no-untyped-def]
    _, client, headers = stack
    assert client.post("/api/runtimes/quiet/test").status_code == 403
    test = client.post("/api/runtimes/quiet/test", headers=headers).json()
    assert test["ok"] is True and test["latency_ms"] is not None
    assert client.get("/api/runtimes/quiet/inspect").json()["capabilities"][0]["supported"] is True
    assert client.post("/api/runtimes/quiet/reconnect", headers=headers).json()["enabled"] is True
    assert client.post("/api/runtimes/nope/test", headers=headers).status_code == 404
    bad = client.put(
        "/api/runtimes/ollama/endpoint", json={"endpoint": "http://evil.example:1"}, headers=headers
    )
    assert bad.status_code == 422
    good = client.put(
        "/api/runtimes/ollama/endpoint",
        json={"endpoint": "http://localhost:12345"},
        headers=headers,
    )
    assert good.json()["endpoint"] == "http://localhost:12345"
    cached = client.get("/api/runtimes").json()
    assert {r["name"] for r in cached} >= {"quiet", "ollama"}


def test_workload_detail_has_timeline_usage_and_metadata(stack) -> None:  # type: ignore[no-untyped-def]
    dock, client, _ = stack
    with dock.workload(
        "job", model="m", runtime="quiet", request_id="req-1", metadata={"k": "v"}
    ) as s:
        s.log("hello")
        dock._monitor.sample()
        running = client.get(f"/api/workloads/{s.id}").json()
        assert running["workload"]["usage"]["pid"] > 0
        assert running["cancellable"] is True
    done = client.get(f"/api/workloads/{s.id}").json()
    assert done["workload"]["usage"] is None  # usage is shown only while running
    assert [e["kind"] for e in done["timeline"]] == ["queued", "started", "finished"]
    assert done["workload"]["request_id"] == "req-1" and done["workload"]["metadata"] == {"k": "v"}
    assert done["logs"][0]["message"] == "hello"


def test_detected_workloads_cannot_be_cancelled(stack) -> None:  # type: ignore[no-untyped-def]
    _, client, headers = stack
    assert client.post("/api/workloads/ext:ollama/cancel", headers=headers).status_code == 409
    assert client.get("/api/workloads/ext:ollama").status_code == 404


def test_analytics_and_trends_endpoints(stack) -> None:  # type: ignore[no-untyped-def]
    dock, client, _ = stack
    with dock.workload("job", model="m", runtime="quiet"):
        pass
    data = client.get("/api/analytics", params={"range": "1h", "model": "m"}).json()
    assert data["totals"]["completed"] == 1 and data["models"] == ["m"]
    assert client.get("/api/analytics", params={"range": "forever"}).status_code == 422
    dock._database().add_sample(__import__("time").time() - 1800, {"cpu": 5.0, "ram_percent": 40.0})
    trends = client.get("/api/resources/trends", params={"range": "1h"}).json()
    assert any(pt["cpu"] == 5.0 for pt in trends["points"]) and trends["first_sample_at"]


def test_large_bodies_are_refused(stack) -> None:  # type: ignore[no-untyped-def]
    _, client, headers = stack
    r = client.put(
        "/api/settings",
        content=b"x" * 70000,
        headers={**headers, "Content-Type": "application/json"},
    )
    assert r.status_code == 413
