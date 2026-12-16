"""Validated configuration."""

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from modeldock.core.errors import ConfigurationError


class ResourcePolicy(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    max_concurrent_workloads: int = Field(2, ge=1)
    max_queue_length: int = Field(20, ge=0)
    max_vram_percent: float = Field(85, gt=0, le=100)
    max_ram_percent: float = Field(80, gt=0, le=100)
    warning_margin_percent: float = Field(10, ge=0, le=50)
    max_workload_ram_bytes: int | None = Field(None, gt=0)
    max_workload_vram_bytes: int | None = Field(None, gt=0)
    on_pressure: Literal["queue", "reject"] = "queue"
    on_unknown_telemetry: Literal["allow", "reject"] = "allow"
    queue_order: Literal["priority", "fifo"] = "priority"


class Settings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    host: Literal["127.0.0.1", "localhost"] = "127.0.0.1"
    port: int = Field(8765, ge=1, le=65535)
    monitoring_interval: float = Field(2, ge=0.5, le=60)
    data_dir: Path = Path.home() / ".modeldock"
    event_retention: int = Field(5000, ge=100, le=1_000_000)
    history_size: int = Field(900, ge=1, le=10_000)
    process_limit: int = Field(15, ge=1, le=100)
    discover_runtimes: bool = True
    dev_origins: tuple[str, ...] = ()
    resource_policy: ResourcePolicy = ResourcePolicy()
    # History is kept only on this machine and pruned by these limits.
    history_retention_days: int = Field(14, ge=1, le=365)
    persist_interval: float = Field(10, ge=1, le=600)  # seconds between stored samples
    # Prompts and responses are never stored unless this is switched on.
    capture_content: bool = False
    environment_name: str = Field("", max_length=64)
    runtime_endpoints: dict[str, str] = {}
    disabled_runtimes: tuple[str, ...] = ()

    @classmethod
    def from_file(cls, path: Path) -> "Settings":
        try:
            return cls.model_validate_json(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ValidationError) as exc:
            raise ConfigurationError(f"Cannot load {path}: {exc}") from exc
