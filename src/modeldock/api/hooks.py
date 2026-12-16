"""Callbacks the API uses to reach the SDK without importing it."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from modeldock.core.config import Settings
from modeldock.workloads.detection import WorkloadObserver


@dataclass
class Hooks:
    observer: WorkloadObserver | None = None
    current_settings: Callable[[], Settings] | None = None
    update_settings: Callable[[dict[str, Any]], Settings] | None = None
    set_endpoint: Callable[[str, str], None] | None = None
    purge: Callable[[str], int] | None = None
