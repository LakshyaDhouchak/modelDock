from pathlib import Path

from fastapi.testclient import TestClient

from modeldock import ModelDock
from modeldock.api.app import create_app


def test_dashboard_actions_reach_the_backend(tmp_path: Path) -> None:
    with ModelDock(data_dir=tmp_path) as dock:
        app = create_app(
            dock.settings,
            dock._registry,
            dock._runtimes,
            workloads=dock._workloads,
            database=dock._database,
            configure=dock.configure_policy,
        )
        client = TestClient(app, base_url="http://127.0.0.1:8765")
        assert client.put("/api/protection/policy", json={}).status_code == 403
        headers = {"X-ModelDock-Token": client.get("/api/session").json()["token"]}
        body = {"max_queue_length": 3}
        assert client.put("/api/protection/policy", json=body, headers=headers).is_success
        assert dock.settings.resource_policy.max_queue_length == 3
        name = dock.status().runtimes[0]
        assert client.post(f"/api/runtimes/{name}/disconnect", headers=headers).is_success
        assert name not in dock._runtimes.enabled()
        assert client.post("/api/runtimes/nope/connect", headers=headers).status_code == 404
        job = dock.register_workload("mine")
        assert client.get(f"/api/workloads/{job.id}").json()["cancellable"] is True
