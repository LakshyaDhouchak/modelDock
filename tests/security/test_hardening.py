import os
import stat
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
            create_app(dock.settings, dock._registry),
            base_url="http://127.0.0.1:8765",
        )

        for headers in ({}, {"origin": "http://evil.example"}):
            got = client.get("/api/session", headers=headers).headers
            assert got["x-frame-options"] == "DENY"
            assert got["cache-control"] == "no-store"


def _client(dock: ModelDock) -> TestClient:
    return TestClient(dock._app(), base_url="http://127.0.0.1:8765")


def test_every_change_endpoint_refuses_foreign_origins_and_missing_tokens(
    tmp_path: Path,
) -> None:
    with ModelDock(data_dir=tmp_path) as dock:
        client = _client(dock)
        token = client.get("/api/session").json()["token"]

        evil = {
            "origin": "http://evil.example",
            "X-ModelDock-Token": token,
        }

        calls = [
            ("PUT", "/api/settings", {"process_limit": 3}),
            ("POST", "/api/data/purge", {"scope": "history"}),
            ("POST", "/api/runtimes/ollama/disconnect", None),
            (
                "PUT",
                "/api/runtimes/ollama/endpoint",
                {"endpoint": "http://127.0.0.1:1"},
            ),
            ("PUT", "/api/protection/policy", {}),
        ]

        for method, url, body in calls:
            assert (
                client.request(
                    method,
                    url,
                    json=body,
                    headers=evil,
                ).status_code
                == 403
            )

            assert (
                client.request(
                    method,
                    url,
                    json=body,
                ).status_code
                == 403
            )


def test_foreign_host_header_is_refused(tmp_path: Path) -> None:
    with ModelDock(data_dir=tmp_path, discover_runtimes=False) as dock:
        client = TestClient(
            dock._app(),
            base_url="http://attacker.example",
        )

        assert client.get("/api/overview").status_code == 400


def test_policy_is_only_read_from_the_local_data_folder(
    tmp_path: Path,
) -> None:
    (tmp_path / "settings.json").write_text(
        '{"runtime_endpoints": {"ollama": "http://example.com"}}',
        encoding="utf-8",
    )

    with ModelDock(data_dir=tmp_path) as dock:
        assert dock._registry.get("ollama").endpoint.startswith("http://127.0.0.1")  # type: ignore[attr-defined]

        assert "Endpoint must be on this machine" in dock.events(5)[0].message


def test_content_security_policy_blocks_foreign_scripts_and_connections(
    tmp_path: Path,
) -> None:
    with ModelDock(data_dir=tmp_path, discover_runtimes=False) as dock:
        csp = _client(dock).get("/api/session").headers["content-security-policy"]

        assert "script-src 'self'" in csp
        assert "connect-src 'self'" in csp
        assert "frame-ancestors 'none'" in csp
        assert "unsafe-eval" not in csp


def test_static_files_cannot_escape_the_dist_folder(
    tmp_path: Path,
) -> None:
    with ModelDock(data_dir=tmp_path, discover_runtimes=False) as dock:
        client = _client(dock)

        paths = (
            "/../../pyproject.toml",
            "/%2e%2e/%2e%2e/etc/passwd",
            "/..%2f..%2fetc/passwd",
        )

        for path in paths:
            response = client.get(path)
            assert "root:" not in response.text
            assert "[project]" not in response.text


def _assert_posix_private(path: Path, expected_mode: int) -> None:
    assert stat.S_IMODE(path.stat().st_mode) == expected_mode


def _assert_windows_private(path: Path) -> None:
    import ntsecuritycon
    import win32api
    import win32con
    import win32security

    token = win32security.OpenProcessToken(
        win32api.GetCurrentProcess(),
        win32con.TOKEN_QUERY,
    )

    try:
        user_sid = win32security.GetTokenInformation(
            token,
            win32security.TokenUser,
        )[0]
    finally:
        win32api.CloseHandle(token)

    expected_sids = {
        win32security.ConvertSidToStringSid(user_sid),
        win32security.ConvertSidToStringSid(
            win32security.CreateWellKnownSid(
                win32security.WinLocalSystemSid,
                None,
            )
        ),
        win32security.ConvertSidToStringSid(
            win32security.CreateWellKnownSid(
                win32security.WinBuiltinAdministratorsSid,
                None,
            )
        ),
    }

    descriptor = win32security.GetNamedSecurityInfo(
        str(path),
        win32security.SE_FILE_OBJECT,
        win32security.DACL_SECURITY_INFORMATION,
    )

    control, _ = descriptor.GetSecurityDescriptorControl()
    assert control & win32security.SE_DACL_PROTECTED

    dacl = descriptor.GetSecurityDescriptorDacl()
    assert dacl is not None
    assert dacl.GetAceCount() == len(expected_sids)

    actual_sids = set()

    for index in range(dacl.GetAceCount()):
        header, access_mask, sid = dacl.GetAce(index)
        ace_type, ace_flags = header

        assert ace_type == win32security.ACCESS_ALLOWED_ACE_TYPE
        assert access_mask == ntsecuritycon.FILE_ALL_ACCESS

        actual_sids.add(win32security.ConvertSidToStringSid(sid))

    assert actual_sids == expected_sids


def _assert_private(path: Path, expected_mode: int) -> None:
    if os.name == "posix":
        _assert_posix_private(path, expected_mode)
    elif os.name == "nt":
        _assert_windows_private(path)
    else:
        pytest.fail(f"Unsupported platform: {os.name}")


def test_data_folder_is_private(tmp_path: Path) -> None:
    folder = tmp_path / "data"

    with ModelDock(
        data_dir=folder,
        discover_runtimes=False,
    ) as dock:
        dock.update_settings(process_limit=4)

        database = folder / "modeldock.db"
        settings = folder / "settings.json"

        assert database.is_file()
        assert settings.is_file()

        _assert_private(folder, 0o700)
        _assert_private(database, 0o600)
        _assert_private(settings, 0o600)


def test_sqlite_sidecars_are_private_while_database_is_open(
    tmp_path: Path,
) -> None:
    folder = tmp_path / "data"

    with ModelDock(
        data_dir=folder,
        discover_runtimes=False,
    ) as dock:
        dock.emit_event("security-test", "permission verification")

        database = folder / "modeldock.db"

        for suffix in ("-wal", "-shm"):
            sidecar = database.with_name(database.name + suffix)

            if sidecar.exists():
                _assert_private(sidecar, 0o600)
