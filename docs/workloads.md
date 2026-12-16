# Workload management

A **workload** is one unit of work: an evaluation run, a batch job, or a single request. ModelDock
records three kinds and is explicit about which it controls.

## The three kinds

| Origin | How it appears | Controllable | Data available |
|---|---|---|---|
| **Managed** | Your code wraps it with `dock.workload(...)` | Queue, limit, cancel | Everything: timing, tokens, logs, per-process usage |
| **External** | A runtime's API reports requests (vLLM `/metrics`, llama.cpp `/slots`), or a runtime process uses at least 25% CPU | No | What was observed |
| **Unknown** | A process holds at least 256 MiB of VRAM and is not a known runtime or managed workload | No | Process name, PID, VRAM |

Only managed workloads can ever be cancelled or limited. ModelDock never kills a process.

## Status lifecycle

```text
               ┌──────────► cancelled
               │
queued ──► running ──► completed
               │
               └──────────► failed
```

| Status | Meaning |
|---|---|
| `queued` | Waiting for admission: concurrency limit, memory budget, or other workloads ahead |
| `running` | Admitted and inside the `with` block |
| `completed` | The block exited normally |
| `failed` | An exception left the block. Only its **type** is stored, e.g. `"TimeoutError"`. |
| `cancelled` | Cancelled while queued, or `check_cancelled()` raised `WorkloadCancelled` |

## Wrapping your work

```python
with dock.workload(
    "nightly-eval",
    runtime="ollama",
    model="llama3",
    priority=5,                    # higher starts first
    timeout=120,                   # max seconds to wait for admission
    ram_estimate=2 * 1024**3,      # your estimate, in bytes
    vram_estimate=6 * 1024**3,
    request_id="eval-2026-12-16",
    metadata={"dataset": "mmlu", "split": "test"},
) as session:
    for batch in batches:
        session.check_cancelled()
        run(batch)
        session.log(f"Batch {batch.index} done")
```

What happens:

1. **Registered.** The workload is created as `queued` and appears in the dashboard immediately.
2. **Admission.** ModelDock checks concurrency, queue position and memory (see
   [Resource protection](protection.md)). If it may not start yet, your thread waits.
3. **Running.** When admitted, status becomes `running` and the block body executes.
4. **Measured.** While it runs, ModelDock samples CPU, RSS and (where NVML allows) VRAM **of your
   process**, plus whole-machine peaks.
5. **Recorded.** On exit the outcome, duration and peaks are saved.

## Priority and ordering

- With `queue_order="priority"` (default), higher `priority` starts first; ties go first-come,
  first-served.
- With `queue_order="fifo"`, priority is ignored.
- **Head-of-line blocking:** if the first workload in the queue does not fit in memory, the ones
  behind it also wait, even if they would fit. This is deliberate. It stops a large job from
  being starved forever by a stream of small ones. Use `timeout` to bound the wait.

## Cancellation

Cancel from the dashboard (Workloads tab → Cancel), the API, or Python:

```python
dock.cancel_workload(workload_id)
```

- **Queued:** removed from the queue immediately; the waiting `with` raises `WorkloadCancelled`.
- **Running:** a flag is set. Your code stops at its next `session.check_cancelled()`. ModelDock
  cannot interrupt arbitrary Python code, so call `check_cancelled()` between steps.

If you never call `check_cancelled()`, a running workload runs to completion despite the request,
and the dashboard shows that cancellation was requested.

## Logs, tokens and metadata

| Call | Stored as | Notes |
|---|---|---|
| `session.log("text", level="info")` | A log line | Common secret patterns (API keys, bearer tokens) are redacted. Do not log prompts. |
| `session.first_token()` | `ttft_seconds` | Time from start to this call; first call only |
| `session.set_tokens(i, o)` | `input_tokens`, `output_tokens` | Used by analytics |
| `session.set_metadata(k="v")` | `metadata` | Short labels only |
| `session.record_content(prompt=..., response=...)` | Content log | **Only when content capture is on**, and redacted. See [Privacy](privacy.md). |

## Resource figures for a workload

| Figure | Scope | Available |
|---|---|---|
| CPU %, RSS | The owning process | While running, from stored samples |
| VRAM | The owning process | Where NVML reports per-process memory (often not on Windows) |
| `system_peak_ram_percent`, `system_peak_vram_bytes` | **Whole machine** | Recorded only while monitoring runs |

Peaks are whole-machine values so you can see what the system went through during the run. They
are not this workload's own usage.

## External and unknown workloads

These are observations, refreshed continuously:

- vLLM: running and waiting request counts from `/metrics`.
- llama.cpp: busy slots from `/slots`.
- Ollama and LM Studio: no activity API, so only a busy process (at least 25% CPU) is reported.
- Unknown: any process with at least 256 MiB of VRAM not attributable to a runtime or managed
  workload, such as a notebook or a game.

Each row has a `note` explaining why it is reported. They have no Cancel action, are not queued,
and do not count against `max_concurrent_workloads`. They **do** count in measured memory, so they
affect admission of your managed workloads.

## Querying workloads

```python
from modeldock import WorkloadStatus

dock.workloads()                             # all managed workloads
dock.workloads(WorkloadStatus.RUNNING)
dock.workload_logs(workload_id)
```

HTTP:

| Method and path | Purpose |
|---|---|
| `GET /api/workloads` | Managed, external and unknown workloads |
| `GET /api/workloads/{id}` | One workload with logs and usage |
| `POST /api/workloads/{id}/cancel` | Cancel (token required). Returns `409` for external or unknown workloads. |
