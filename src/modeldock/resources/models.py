"""Telemetry models. None means the value could not be measured."""

from datetime import datetime

from pydantic import BaseModel

from modeldock.core.models import WorkloadUsage


class CpuStats(BaseModel):
    name: str | None
    logical_cores: int | None
    physical_cores: int | None
    percent: float | None
    temperature_c: float | None


class MemoryStats(BaseModel):
    total_bytes: int
    available_bytes: int
    percent: float


class DiskStats(BaseModel):
    path: str
    total_bytes: int
    free_bytes: int
    percent: float


class GpuStats(BaseModel):
    index: int
    name: str | None
    percent: float | None
    vram_total_bytes: int | None
    vram_used_bytes: int | None
    temperature_c: float | None


class ProcessStats(BaseModel):
    pid: int
    name: str
    cpu_percent: float | None  # share of one core; can exceed 100
    rss_bytes: int | None
    vram_bytes: int | None = None


class ResourceSnapshot(BaseModel):
    timestamp: datetime
    cpu: CpuStats | None
    memory: MemoryStats | None
    disk: DiskStats | None
    gpus: list[GpuStats]
    processes: list[ProcessStats]
    sources: list[str]
    errors: dict[str, str]
    workload_usage: list[WorkloadUsage] = []
    interval_seconds: float | None = None  # how often the monitor samples


class HistoryPoint(BaseModel):
    """One stored point. Values are averages over the bucket it represents."""

    ts: float
    cpu: float | None
    ram_percent: float | None
    ram_percent_max: float | None
    ram_used: float | None
    ram_total: float | None
    gpu_percent: float | None
    vram_used: float | None
    vram_used_max: float | None
    vram_total: float | None
    gpu_temp: float | None
    disk_percent: float | None
