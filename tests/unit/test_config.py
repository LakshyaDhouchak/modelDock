from pathlib import Path

import pytest

from modeldock import ConfigurationError, LifecycleState, ModelDock, Settings


def test_overrides_are_validated() -> None:
    assert ModelDock(port=9000).settings.port == 9000
    assert ModelDock().status().state is LifecycleState.STOPPED
    with pytest.raises(ConfigurationError):
        ModelDock(monitoring_interval=0)


def test_bad_config_file(tmp_path: Path) -> None:
    (tmp_path / "c.json").write_text('{"host": "0.0.0.0"}')
    with pytest.raises(ConfigurationError):
        Settings.from_file(tmp_path / "c.json")
