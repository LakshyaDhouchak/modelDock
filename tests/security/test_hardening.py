from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from modeldock import ModelDock
from modeldock.api.app import create_app
from modeldock.core.redact import redact


@pytest.mark.parametrize(
    "text",
    [
        '{"password": "hunter2"}',
        "Authorization: Basic aHVudGVyMg==hunter2",
        "Bearer hunter2",
        "key hf_hunter2hunter2",
    ],
)
def test_secrets_are_redacted(text: str) -> None:
    assert "hunter2" not in redact(text)


def test_headers_and_stored_events(tmp_path: Path) -> None:
    with ModelDock(data_dir=tmp_path, discover_runtimes=False) as dock:
        assert "abc123" not in dock.emit_event("t", "token=abc123").message
        client = TestClient(
            create_app(dock.settings, dock._registry), base_url="http://127.0.0.1:8765"
        )
        for headers in ({}, {"origin": "http://evil.example"}):
            got = client.get("/api/session", headers=headers).headers
            assert got["x-frame-options"] == "DENY" and got["cache-control"] == "no-store"


def _client(dock: ModelDock) -> TestClient:
    return TestClient(dock._app(), base_url="http://127.0.0.1:8765")


def test_every_change_endpoint_refuses_foreign_origins_and_missing_tokens(tmp_path: Path) -> None:
    with ModelDock(data_dir=tmp_path) as dock:
        client = _client(dock)
        token = client.get("/api/session").json()["token"]
        evil = {"origin": "http://evil.example", "X-ModelDock-Token": token}
        calls = [
            ("PUT", "/api/settings", {"process_limit": 3}),
            ("POST", "/api/data/purge", {"scope": "history"}),
            ("POST", "/api/runtimes/ollama/disconnect", None),
            ("PUT", "/api/runtimes/ollama/endpoint", {"endpoint": "http://127.0.0.1:1"}),
            ("PUT", "/api/protection/policy", {}),
        ]
        for method, url, body in calls:
            assert client.request(method, url, json=body, headers=evil).status_code == 403
            assert client.request(method, url, json=body).status_code == 403


def test_foreign_host_header_is_refused(tmp_path: Path) -> None:
    with ModelDock(data_dir=tmp_path, discover_runtimes=False) as dock:
        client = TestClient(dock._app(), base_url="http://attacker.example")
        assert client.get("/api/overview").status_code == 400


def test_policy_is_only_read_from_the_local_data_folder(tmp_path: Path) -> None:
    (tmp_path / "settings.json").write_text(
        '{"runtime_endpoints": {"ollama": "http://example.com"}}'
    )
    with ModelDock(data_dir=tmp_path) as dock:
        assert dock._registry.get("ollama").endpoint.startswith("http://127.0.0.1")  # type: ignore[attr-defined]
        assert "Endpoint must be on this machine" in dock.events(5)[0].message


def test_content_security_policy_blocks_foreign_scripts_and_connections(tmp_path: Path) -> None:
    with ModelDock(data_dir=tmp_path, discover_runtimes=False) as dock:
        csp = _client(dock).get("/api/session").headers["content-security-policy"]
        assert "script-src 'self'" in csp and "connect-src 'self'" in csp
        assert "frame-ancestors 'none'" in csp and "unsafe-eval" not in csp


def test_static_files_cannot_escape_the_dist_folder(tmp_path: Path) -> None:
    with ModelDock(data_dir=tmp_path, discover_runtimes=False) as dock:
        client = _client(dock)
        for path in ("/../../pyproject.toml", "/%2e%2e/%2e%2e/etc/passwd", "/..%2f..%2fetc/passwd"):
            r = client.get(path)
            assert "root:" not in r.text and "[project]" not in r.text


def test_data_folder_is_private(tmp_path: Path) -> None:
    import os
    import stat

    if os.name != "posix":
        pytest.skip("POSIX permissions")
    folder = tmp_path / "data"
    with ModelDock(data_dir=folder, discover_runtimes=False) as dock:
        dock.update_settings(process_limit=4)
    assert stat.S_IMODE(folder.stat().st_mode) == 0o700
    for name in ("modeldock.db", "settings.json"):
        assert stat.S_IMODE((folder / name).stat().st_mode) == 0o600
