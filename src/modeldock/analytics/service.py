"""Analytics are computed on request from data ModelDock actually stored.

Nothing is estimated or back-filled: when no workload or sample exists for a period the
result says so instead of showing zeros that look like measurements.
"""

import statistics
from datetime import datetime, timedelta, timezone
from typing import Literal

from pydantic import BaseModel

from modeldock.core.models import Workload, WorkloadStatus
from modeldock.storage.database import Database

Range = Literal["1h", "6h", "24h", "7d", "30d", "all"]
SPANS = {
    "1h": timedelta(hours=1),
    "6h": timedelta(hours=6),
    "24h": timedelta(hours=24),
    "7d": timedelta(days=7),
    "30d": timedelta(days=30),
}
LATENCY_BUCKETS = (
    ("< 1 s", 0, 1),
    ("1–5 s", 1, 5),
    ("5–15 s", 5, 15),
    ("15–60 s", 15, 60),
    ("1–5 min", 60, 300),
    ("> 5 min", 300, float("inf")),
)
INCIDENT_TYPES = ("resource.warning", "workload.rejected")
TIMELINE_BUCKETS = 24


class Totals(BaseModel):
    workloads: int
    completed: int
    failed: int
    cancelled: int
    queued: int
    running: int
    success_rate: float | None  # completed / (completed + failed); cancellations excluded
    failure_rate: float | None


class DurationStats(BaseModel):
    samples: int
    average: float | None
    median: float | None
    p95: float | None
    maximum: float | None


class Bucket(BaseModel):
    label: str
    count: int


class TimelinePoint(BaseModel):
    start: datetime
    completed: int
    failed: int
    cancelled: int


class ThroughputPoint(BaseModel):
    at: datetime
    tokens_per_second: float


class Throughput(BaseModel):
    samples: int
    average_tokens_per_second: float | None
    input_tokens: int | None
    output_tokens: int | None
    average_ttft_seconds: float | None
    series: list[ThroughputPoint]


class Usage(BaseModel):
    name: str
    workloads: int
    failed: int
    average_duration: float | None
    average_tokens_per_second: float | None


class Peak(BaseModel):
    value: float
    at: datetime


class Peaks(BaseModel):
    ram_percent: Peak | None
    vram_bytes: Peak | None
    gpu_percent: Peak | None
    cpu_percent: Peak | None
    samples_in_range: int


class Incident(BaseModel):
    at: datetime
    type: str
    message: str


class Analytics(BaseModel):
    range: str
    start: datetime | None
    end: datetime
    collected_since: datetime | None  # earliest stored workload or sample
    totals: Totals
    duration: DurationStats
    latency_distribution: list[Bucket]
    throughput: Throughput
    timeline: list[TimelinePoint]
    by_model: list[Usage]
    by_runtime: list[Usage]
    peaks: Peaks
    incidents: list[Incident]
    incident_count: int
    models: list[str]  # for filters, from all stored workloads
    runtimes: list[str]


def _percentile(values: list[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(round(q * (len(ordered) - 1))))]


def _mean(values: list[float]) -> float | None:
    return statistics.fmean(values) if values else None


def _usage(name: str, items: list[Workload]) -> Usage:
    durations = [w.duration_seconds for w in items if w.duration_seconds is not None]
    speeds = [w.tokens_per_second for w in items if w.tokens_per_second is not None]
    return Usage(
        name=name,
        workloads=len(items),
        failed=sum(w.status is WorkloadStatus.FAILED for w in items),
        average_duration=_mean(durations),
        average_tokens_per_second=_mean(speeds),
    )


def _when(w: Workload) -> datetime | None:
    return w.finished_at or w.started_at or w.created_at


def compute(
    db: Database,
    range_: Range = "24h",
    *,
    model: str | None = None,
    runtime: str | None = None,
    status: WorkloadStatus | None = None,
    now: datetime | None = None,
) -> Analytics:
    now = now or datetime.now(timezone.utc)
    start = None if range_ == "all" else now - SPANS[range_]
    everything = [w for w in db.workloads() if w.origin.value == "managed"]
    scoped = [
        w
        for w in everything
        if (start is None or ((t := _when(w)) is not None and t >= start))
        and (model is None or w.model == model)
        and (runtime is None or w.runtime == runtime)
        and (status is None or w.status is status)
    ]

    def count(s: WorkloadStatus) -> int:
        return sum(w.status is s for w in scoped)

    done, failed = count(WorkloadStatus.COMPLETED), count(WorkloadStatus.FAILED)
    judged = done + failed
    totals = Totals(
        workloads=len(scoped),
        completed=done,
        failed=failed,
        cancelled=count(WorkloadStatus.CANCELLED),
        queued=count(WorkloadStatus.QUEUED),
        running=count(WorkloadStatus.RUNNING),
        success_rate=done / judged if judged else None,
        failure_rate=failed / judged if judged else None,
    )

    durations = [w.duration_seconds for w in scoped if w.duration_seconds is not None]
    duration = DurationStats(
        samples=len(durations),
        average=_mean(durations),
        median=_percentile(durations, 0.5),
        p95=_percentile(durations, 0.95),
        maximum=max(durations, default=None),
    )
    distribution = [
        Bucket(label=label, count=sum(lo <= d < hi for d in durations))
        for label, lo, hi in LATENCY_BUCKETS
    ]

    rated = [w for w in scoped if w.tokens_per_second is not None and w.finished_at]
    ttfts = [w.ttft_seconds for w in scoped if w.ttft_seconds is not None]
    inputs = [w.input_tokens for w in scoped if w.input_tokens is not None]
    outputs = [w.output_tokens for w in scoped if w.output_tokens is not None]
    throughput = Throughput(
        samples=len(rated),
        average_tokens_per_second=_mean(
            [w.tokens_per_second for w in rated if w.tokens_per_second]
        ),
        input_tokens=sum(inputs) if inputs else None,
        output_tokens=sum(outputs) if outputs else None,
        average_ttft_seconds=_mean(ttfts),
        series=[
            ThroughputPoint(at=w.finished_at, tokens_per_second=w.tokens_per_second)
            for w in sorted(rated, key=lambda w: w.finished_at or now)[-200:]
            if w.finished_at and w.tokens_per_second is not None
        ],
    )

    stamps = [t for w in scoped if (t := _when(w)) is not None]
    origin = start or min(stamps, default=now)
    width = max((now - origin) / TIMELINE_BUCKETS, timedelta(seconds=1))
    timeline = [
        TimelinePoint(start=origin + width * i, completed=0, failed=0, cancelled=0)
        for i in range(TIMELINE_BUCKETS)
    ]
    for w in scoped:
        t = _when(w)
        if t is None or w.status not in (
            WorkloadStatus.COMPLETED,
            WorkloadStatus.FAILED,
            WorkloadStatus.CANCELLED,
        ):
            continue
        slot = timeline[min(TIMELINE_BUCKETS - 1, max(0, int((t - origin) / width)))]
        setattr(slot, w.status.value, getattr(slot, w.status.value) + 1)

    def group(key: str) -> list[Usage]:
        names = sorted({getattr(w, key) for w in scoped if getattr(w, key)})
        rows = [_usage(n, [w for w in scoped if getattr(w, key) == n]) for n in names]
        return sorted(rows, key=lambda u: -u.workloads)

    since = start.timestamp() if start else None
    peaks_raw = db.sample_peaks(since)

    def peak(key: str) -> Peak | None:
        found = peaks_raw.get(key)
        return (
            None
            if not found
            else Peak(value=float(found[0]), at=datetime.fromtimestamp(found[1], timezone.utc))
        )

    in_range = db.samples(since if since is not None else 0.0, 1)
    incidents = db.events_since(start, INCIDENT_TYPES, 1000)
    first_sample = db.first_sample_time()
    first_times = [t for w in everything if (t := w.created_at) is not None]
    candidates = [min(first_times)] if first_times else []
    if first_sample is not None:
        candidates.append(datetime.fromtimestamp(first_sample, timezone.utc))

    return Analytics(
        range=range_,
        start=start,
        end=now,
        collected_since=min(candidates) if candidates else None,
        totals=totals,
        duration=duration,
        latency_distribution=distribution,
        throughput=throughput,
        timeline=timeline,
        by_model=group("model"),
        by_runtime=group("runtime"),
        peaks=Peaks(
            ram_percent=peak("ram_percent"),
            vram_bytes=peak("vram_used"),
            gpu_percent=peak("gpu_percent"),
            cpu_percent=peak("cpu"),
            samples_in_range=sum(int(p["n"] or 0) for p in in_range),
        ),
        incidents=[
            Incident(at=e.created_at, type=e.type, message=e.message) for e in incidents[-50:]
        ],
        incident_count=len(incidents),
        models=sorted({w.model for w in everything if w.model}),
        runtimes=sorted({w.runtime for w in everything if w.runtime}),
    )
