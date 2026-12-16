import socket
import urllib.request
from pathlib import Path

import pytest

from modeldock import LifecycleState, ModelDock, Settings, StartupError, StorageError


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def test_start_stop_restart(tmp_path: Path) -> None:
    port = free_port()
    with ModelDock(port=port, data_dir=tmp_path) as dock:
        for _ in range(2):
            dock.start(block=False)
            assert dock.status().state is LifecycleState.RUNNING
            with urllib.request.urlopen(f"{dock.status().url}/api/health") as response:  # noqa: S310
                assert response.status == 200
            with pytest.raises(StartupError):
                ModelDock(port=port, data_dir=tmp_path).start(block=False)
            dock.stop()
            assert dock.status().state is LifecycleState.STOPPED


def test_data_persists_and_is_bounded(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path, event_retention=100)
    with ModelDock(settings) as dock:
        workload = dock.register_workload("job")
        for i in range(105):
            dock.emit_event("test", str(i))
    with ModelDock(settings) as dock:
        assert dock.workloads() == [workload]
        assert len(dock.events(1000)) == 100
        assert dock.events(1)[0].message == "104"


def test_corrupt_database_is_set_aside_not_deleted(tmp_path: Path) -> None:
    (tmp_path / "modeldock.db").write_text("not a database" * 100)
    with ModelDock(data_dir=tmp_path, discover_runtimes=False) as dock:
        assert dock.events(10)[0].type == "storage.recovered"
        dock.register_workload("after-recovery")
    kept = list(tmp_path.glob("modeldock.db.corrupt-*"))
    assert len(kept) == 1 and kept[0].read_text().startswith("not a database")


def test_unusable_data_folder_is_a_storage_error(tmp_path: Path) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("x")
    with pytest.raises(StorageError):
        ModelDock(data_dir=blocker / "inside").initialize()
