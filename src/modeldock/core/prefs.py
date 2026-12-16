"""Settings changed from the dashboard or SDK are kept in one small JSON file."""

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from modeldock.core.config import Settings
from modeldock.core.errors import ConfigurationError
from modeldock.core.permissions import secure_directory, secure_file

FILE = "settings.json"
# Only these can be changed after start and are therefore remembered.
PERSISTED = (
    "monitoring_interval",
    "event_retention",
    "history_retention_days",
    "persist_interval",
    "process_limit",
    "capture_content",
    "environment_name",
    "resource_policy",
    "runtime_endpoints",
    "disabled_runtimes",
)


def load(data_dir: Path) -> tuple[dict[str, Any], str | None]:
    """Return remembered values and, when the file is unusable, a human-readable problem.

    An unusable file is renamed so it is neither lost nor read again.
    """
    path = data_dir / FILE
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}, None
    except (OSError, UnicodeError) as exc:
        return {}, f"Cannot read {path}: {exc}"
    try:
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("expected a JSON object")
        known = {k: v for k, v in data.items() if k in PERSISTED}
        Settings.model_validate({**Settings().model_dump(), **known})
    except ValueError as exc:  # includes json and pydantic validation errors
        aside = path.with_name(f"{FILE}.invalid")
        try:
            os.replace(path, aside)
        except OSError:
            pass
        return {}, f"Ignored invalid {FILE} ({exc.__class__.__name__}); kept as {aside.name}"
    return known, None



def save(data_dir: Path, values: dict[str, Any]) -> None:
    """Write settings atomically with private filesystem permissions."""
    path = data_dir / FILE
    temp: str | None = None

    try:
        secure_directory(data_dir)

        fd, temp = tempfile.mkstemp(
            dir=data_dir,
            prefix=".settings-",
            suffix=".tmp",
        )

        # Secure the temporary file before writing sensitive settings.
        secure_file(Path(temp))

        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(values, handle, indent=2, sort_keys=True)

        os.replace(temp, path)
        temp = None

        # Enforce permissions on the final destination as well.
        secure_file(path)

    except OSError as exc:
        raise ConfigurationError(
            f"Cannot save {path}: {exc}"
        ) from exc
    finally:
        if temp is not None:
            Path(temp).unlink(missing_ok=True)
