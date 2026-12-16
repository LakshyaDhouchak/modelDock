"""Domain models. None means unavailable; values are never invented."""

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, computed_field


class ConnectionState(str, Enum):
    CONNECTED = "connected"
    DISCONNECTED = "disconnected"
    ERROR = "error"


class WorkloadStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class WorkloadOrigin(str, Enum):
    MANAGED = "managed"
    EXTERNAL = "external"
    UNKNOWN = "unknown"


class RuntimeHealth(BaseModel):
    state: ConnectionState
    checked_at: datetime
    version: str | None = None
    error: str | None = None


class RuntimeActivity(BaseModel):
    """What a runtime itself reports about requests in flight. None means it does not say."""

    active_requests: int | None = None
    waiting_requests: int | None = None
    source: str


class ModelInfo(BaseModel):
    name: str
    runtime: str
    parameter_size: str | None = None
    quantization: str | None = None
    loaded: bool | None = None
    memory_bytes: int | None = None
    vram_bytes: int | None = None
    size_bytes: int | None = None
    family: str | None = None
    format: str | None = None
    context_length: int | None = None


class Workload(BaseModel):
    id: str
    name: str
    origin: WorkloadOrigin
    status: WorkloadStatus
    model: str | None = None
    runtime: str | None = None
    priority: int = 0
    created_at: datetime | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    owner: str | None = None
    cancel_requested: bool = False
    ram_estimate_bytes: int | None = None
    vram_estimate_bytes: int | None = None
    decision: str | None = None  # why it is waiting or what was warned
    error: str | None = None
    ttft_seconds: float | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    system_peak_ram_percent: float | None = None  # whole machine, not this workload
    system_peak_vram_bytes: int | None = None
    request_id: str | None = None  # your own identifier for the request, if any
    metadata: dict[str, str] = {}
    note: str | None = None  # why ModelDock reports this (detected workloads)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def pid(self) -> int | None:
        """Process that owns a managed workload."""
        try:
            return int((self.owner or "").split(":")[0])
        except ValueError:
            return None

    @computed_field  # type: ignore[prop-decorator]
    @property
    def queue_seconds(self) -> float | None:
        if self.created_at is None or self.started_at is None:
            return None
        return max(0.0, (self.started_at - self.created_at).total_seconds())

    @computed_field  # type: ignore[prop-decorator]
    @property
    def controllable(self) -> bool:
        """Only ModelDock-managed workloads can ever be controlled."""
        return self.origin is WorkloadOrigin.MANAGED

    @computed_field  # type: ignore[prop-decorator]
    @property
    def duration_seconds(self) -> float | None:
        if self.started_at is None or self.finished_at is None:
            return None
        return (self.finished_at - self.started_at).total_seconds()

    @computed_field  # type: ignore[prop-decorator]
    @property
    def tokens_per_second(self) -> float | None:
        duration = self.duration_seconds
        if duration is None or self.output_tokens is None:
            return None
        generating = duration - (self.ttft_seconds or 0)
        return self.output_tokens / generating if generating > 0 else None


class LogEntry(BaseModel):
    created_at: datetime
    level: str
    message: str


class Event(BaseModel):
    id: int
    created_at: datetime
    type: str
    message: str


class LifecycleState(str, Enum):
    STOPPED = "stopped"
    STARTING = "starting"
    RUNNING = "running"
    STOPPING = "stopping"


class DockStatus(BaseModel):
    state: LifecycleState
    url: str
    data_dir: str
    runtimes: list[str]


class WorkloadUsage(BaseModel):
    """Measured for one process. A process can run more than the workload being tracked."""

    workload_id: str
    pid: int | None
    cpu_percent: float | None = None  # share of one core; can exceed 100
    rss_bytes: int | None = None
    vram_bytes: int | None = None
    gpu_percent: float | None = None


class RuntimeSnapshot(BaseModel):
    name: str
    enabled: bool
    endpoint: str | None
    capabilities: list[str]
    health: RuntimeHealth | None
    model_count: int | None
    latency_ms: float | None = None
    activity: RuntimeActivity | None = None
    description: str = ""


class ConnectionTest(BaseModel):
    runtime: str
    ok: bool
    state: ConnectionState
    checked_at: datetime
    latency_ms: float | None = None
    version: str | None = None
    model_count: int | None = None
    error: str | None = None
    endpoint: str | None = None


class CapabilityInfo(BaseModel):
    name: str
    supported: bool
    note: str


class RuntimeInspection(BaseModel):
    name: str
    description: str
    endpoint: str | None
    enabled: bool
    version: str | None
    capabilities: list[CapabilityInfo]
    limitations: list[str]
    health: RuntimeHealth | None
