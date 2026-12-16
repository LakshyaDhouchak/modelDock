import sqlite3
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from websockets.sync.client import connect

from modeldock import ModelDock
from modeldock.api.app import create_app
from modeldock.storage.database import Database


def test_stream_resumes_and_checks_origin(tmp_path: Path) -> None:
    with ModelDock(data_dir=tmp_path, discover_runtimes=False) as dock:
        first = dock.emit_event("test.a", "one")
        dock.emit_event("test.b", "two")
        app = create_app(dock.settings, dock._registry, database=dock._database)
        with TestClient(app, base_url="http://127.0.0.1:8765") as client:
            with client.websocket_connect(f"ws://127.0.0.1/api/ws?after={first.id}") as ws:
                assert ws.receive_json() == {"type": "hello", "cursor": first.id}
                assert ws.receive_json()["data"]["message"] == "two"
                assert ws.receive_json()["type"] == "resources"
            with pytest.raises(WebSocketDisconnect):
                with client.websocket_connect(
                    "ws://127.0.0.1/api/ws", headers={"origin": "http://evil.example"}
                ):
                    pass
            found = client.get("/api/events", params={"type": "test.a"}).json()
            assert [e["message"] for e in found] == ["one"]


def test_server_stops_with_an_open_socket(tmp_path: Path) -> None:
    with ModelDock(data_dir=tmp_path, port=8799, discover_runtimes=False) as dock:
        dock.start(block=False)
        with connect("ws://127.0.0.1:8799/api/ws") as ws:
            ws.recv(timeout=5)
            started = time.monotonic()
            dock.stop()
            assert time.monotonic() - started < 5
            assert dock.status().state.value == "stopped"


def test_migration_keeps_data_and_backs_up(tmp_path: Path) -> None:
    old = sqlite3.connect(tmp_path / "modeldock.db")
    old.executescript(
        "CREATE TABLE events (id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL,"
        " type TEXT NOT NULL, message TEXT NOT NULL);"
        "INSERT INTO events VALUES (1, '2026-01-01T00:00:00+00:00', 't', 'kept');"
        "PRAGMA user_version = 1;"
    )
    old.close()
    db = Database(tmp_path, 100)
    assert db.events(10)[0].message == "kept" and db.workloads() == []
    db.close()
    assert (tmp_path / "modeldock.db.v1.bak").exists()
