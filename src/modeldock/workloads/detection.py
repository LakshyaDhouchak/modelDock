"""Workloads ModelDock sees but does not run.

These are reported for visibility only. They carry no owner, cannot be cancelled and are
never counted against ModelDock's own limits.
"""

import os
from collections.abc import Callable

from modeldock.core.models import (
    RuntimeActivity,
    Workload,
    WorkloadOrigin,
    WorkloadStatus,
    WorkloadUsage,
)
from modeldock.resources.models import ProcessStats, ResourceSnapshot

MIB = 1024**2
UNKNOWN_VRAM_BYTES = 256 * MIB  # smaller GPU users are desktop apps, not model workloads
BUSY_CPU_PERCENT = 25.0  # a runtime process this busy is probably serving a request

RUNTIME_PROCESSES = {
    "ollama": "ollama",
    "ollama app": "ollama",
    "ollama_llama_server": "ollama",
    "llama-server": "llama.cpp",
    "llama-cli": "llama.cpp",
    "llama-run": "llama.cpp",
    "lm studio": "lmstudio",
    "lm-studio": "lmstudio",
    "lms": "lmstudio",
    "vllm": "vllm",
}


def runtime_of(process_name: str) -> str | None:
    name = process_name.lower()
    return RUNTIME_PROCESSES.get(name.removesuffix(".exe"))


def is_runtime_process(process_name: str) -> bool:
    return runtime_of(process_name) is not None


class Observation:
    def __init__(self) -> None:
        self.workloads: list[Workload] = []
        self.usage: dict[str, WorkloadUsage] = {}


def _usage(id_: str, processes: list[ProcessStats]) -> WorkloadUsage:
    cpu = [p.cpu_percent for p in processes if p.cpu_percent is not None]
    rss = [p.rss_bytes for p in processes if p.rss_bytes is not None]
    vram = [p.vram_bytes for p in processes if p.vram_bytes is not None]
    return WorkloadUsage(
        workload_id=id_,
        pid=processes[0].pid if len(processes) == 1 else None,
        cpu_percent=sum(cpu) if cpu else None,
        rss_bytes=sum(rss) if rss else None,
        vram_bytes=sum(vram) if vram else None,
    )


def _entry(id_: str, name: str, origin: WorkloadOrigin, runtime: str | None, note: str) -> Workload:
    return Workload(
        id=id_,
        name=name,
        origin=origin,
        status=WorkloadStatus.RUNNING,
        runtime=runtime,
        note=note,
    )


def observe(
    snapshot: ResourceSnapshot | None,
    activity: dict[str, RuntimeActivity],
    managed_pids: set[int],
    reported: set[str] | None = None,
) -> Observation:
    """Combine what runtimes report with what the process list shows.

    `reported` names the runtimes that can report activity through their API; for those, a
    busy process alone is not treated as a workload.
    """
    result = Observation()
    if snapshot is None:
        return result
    ours = managed_pids | {os.getpid()}
    by_runtime: dict[str, list[ProcessStats]] = {}
    for p in snapshot.processes:
        runtime = runtime_of(p.name)
        if runtime and p.pid not in ours:
            by_runtime.setdefault(runtime, []).append(p)
    known_pids = {p.pid for group in by_runtime.values() for p in group}

    for runtime, report in sorted(activity.items()):
        if (report.active_requests or 0) > 0:
            id_ = f"ext:{runtime}"
            waiting = f", {report.waiting_requests} waiting" if report.waiting_requests else ""
            result.workloads.append(
                _entry(
                    id_,
                    f"{runtime}: {report.active_requests} request(s) in flight",
                    WorkloadOrigin.EXTERNAL,
                    runtime,
                    f"Reported by the runtime ({report.source}){waiting}. "
                    "Started outside ModelDock; ModelDock cannot control it.",
                )
            )
            result.usage[id_] = _usage(id_, by_runtime.get(runtime, []))

    reporting = {r for r, a in activity.items() if a.active_requests is not None}
    reporting |= reported or set()
    for runtime, procs in sorted(by_runtime.items()):
        if runtime in reporting:
            continue
        for p in procs:
            if (p.cpu_percent or 0) >= BUSY_CPU_PERCENT:
                id_ = f"ext:{runtime}:{p.pid}"
                result.workloads.append(
                    _entry(
                        id_,
                        f"{runtime}: busy process {p.name} ({p.pid})",
                        WorkloadOrigin.EXTERNAL,
                        runtime,
                        f"Inferred from CPU use ({p.cpu_percent:.0f}% of a core); the runtime does "
                        "not report requests. ModelDock cannot control it.",
                    )
                )
                result.usage[id_] = _usage(id_, [p])

    for p in snapshot.processes:
        if p.pid in ours or p.pid in known_pids or (p.vram_bytes or 0) < UNKNOWN_VRAM_BYTES:
            continue
        id_ = f"unk:{p.pid}"
        result.workloads.append(
            _entry(
                id_,
                f"{p.name} ({p.pid})",
                WorkloadOrigin.UNKNOWN,
                None,
                f"Uses {(p.vram_bytes or 0) / MIB:.0f} MiB of GPU memory. ModelDock does not "
                "know what this process is doing and cannot control it.",
            )
        )
        result.usage[id_] = _usage(id_, [p])
    return result


class WorkloadObserver:
    def __init__(
        self,
        snapshot: Callable[[], ResourceSnapshot | None],
        activity: Callable[[], dict[str, RuntimeActivity]],
        managed_pids: Callable[[], set[int]],
    ) -> None:
        self._snapshot = snapshot
        self._activity = activity
        self._managed = managed_pids

    def observe(self) -> Observation:
        return observe(self._snapshot(), self._activity(), self._managed())
