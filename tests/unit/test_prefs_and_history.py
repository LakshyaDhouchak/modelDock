import os
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest

from modeldock import ConfigurationError, ModelDock, ResourcePolicy
from modeldock.core import prefs
from modeldock.core.models import WorkloadStatus
from modeldock.storage.database import Database


def test_policy_and_settings_survive_restart(tmp_path: Path) -> None:
    with ModelDock(data_dir=tmp_path, discover_runtimes=False) as dock:
        dock.configure_policy(ResourcePolicy(max_concurrent_workloads=5, max_ram_percent=70))
        dock.update_settings(
            monitoring_interval=3,
            capture_content=True,
            environment_name="lab",
        )

    with ModelDock(data_dir=tmp_path, discover_runtimes=False) as again:
        assert again.settings.resource_policy.max_concurrent_workloads == 5
        assert again.settings.monitoring_interval == 3
        assert again.settings.capture_content is True
        assert again.settings.environment_name == "lab"

    if os.name == "posix":
        settings_file = tmp_path / "settings.json"
        assert oct(settings_file.stat().st_mode & 0o777) == "0o600"


def test_values_passed_in_code_beat_remembered_ones(tmp_path: Path) -> None:
    with ModelDock(data_dir=tmp_path, discover_runtimes=False) as dock:
        dock.update_settings(monitoring_interval=9)

    with ModelDock(
        data_dir=tmp_path,
        monitoring_interval=1,
        discover_runtimes=False,
    ) as again:
        assert again.settings.monitoring_interval == 1


def test_invalid_settings_file_is_set_aside_and_reported(tmp_path: Path) -> None:
    (tmp_path / "settings.json").write_text('{"monitoring_interval": -4}')

    with ModelDock(data_dir=tmp_path, discover_runtimes=False) as dock:
        assert dock.settings.monitoring_interval == 2
        assert dock.events(5)[0].type == "config.invalid"

    assert (tmp_path / "settings.json.invalid").exists()
    assert not (tmp_path / "settings.json").exists()


def test_unknown_or_bad_settings_are_rejected(tmp_path: Path) -> None:
    with ModelDock(data_dir=tmp_path, discover_runtimes=False) as dock:
        with pytest.raises(ConfigurationError):
            dock.update_settings(host="0.0.0.0")

        with pytest.raises(ConfigurationError):
            dock.update_settings(monitoring_interval=0)


def test_prefs_ignore_unknown_keys(tmp_path: Path) -> None:
    (tmp_path / "settings.json").write_text('{"port": 1, "process_limit": 7}')

    loaded, problem = prefs.load(tmp_path)

    assert loaded == {"process_limit": 7}
    assert problem is None


def test_history_is_stored_downsampled_pruned_and_purged(tmp_path: Path) -> None:
    db = Database(tmp_path, 100)
    now = time.time()

    for i in range(100):
        db.add_sample(now - 1000 + i * 10, {"cpu": float(i), "ram_percent": 50.0})

    db.add_sample(now - 40 * 86400, {"cpu": 1.0})

    assert db.sample_count() == 101

    points = db.samples(now - 1010, 10)
    assert 8 <= len(points) <= 12
    assert points[0]["ram_percent"] == 50.0
    assert points[0]["gpu_percent"] is None

    peaks = db.sample_peaks(now - 2000)
    assert peaks["cpu"][0] == 99.0
    assert peaks["vram_used"] is None

    db.prune_samples(now - 30 * 86400)
    assert db.sample_count() == 100

    assert db.purge("history") >= 100
    assert db.sample_count() == 0

    with pytest.raises(Exception, match="Unknown data scope"):
        db.purge("everything")


def test_workload_samples_follow_the_workload(tmp_path: Path) -> None:
    with ModelDock(data_dir=tmp_path, discover_runtimes=False) as dock:
        db = dock._database()
        job = dock.register_workload("x")

        db.add_workload_sample(job.id, 1.0, 10.0, 1000, None, None)
        assert db.workload_samples(job.id)[0]["rss"] == 1000

        db.add_workload_sample("orphan", 1.0, 1.0, 1, None, None)

        # Finalize the queued workload without invoking hardware admission.
        dock._workloads.finish(job.id, WorkloadStatus.CANCELLED)

        db.save_workload(db.workload(job.id))

        assert db.workload_samples(job.id)[0]["rss"] == 1000
        assert db.workload_samples("orphan") == []


def test_content_is_dropped_unless_capture_is_on(tmp_path: Path) -> None:
    with ModelDock(data_dir=tmp_path, discover_runtimes=False) as dock:
        with dock.workload("a") as session:
            assert session.record_content("my secret prompt", "answer") is False

        dock.update_settings(capture_content=True)

        with dock.workload("b") as session:
            assert session.record_content("hello password=hunter2") is True
            workload_id = session.id

        logs = dock.workload_logs(workload_id)

        assert any(entry.level == "content" for entry in logs)
        assert not any("hunter2" in entry.message for entry in logs)

        assert dock.purge_data("content") == 1
        assert not [event for event in dock.workload_logs(workload_id) if event.level == "content"]

    _ = datetime.now(timezone.utc)
