# Python SDK reference

```python
from modeldock import ModelDock, ResourcePolicy, Settings, WorkloadStatus
```

Everything below is available from the top-level `modeldock` package and is covered by semantic
versioning. Modules not listed here, and names starting with `_`, are internal.

- [Creating a ModelDock](#creating-a-modeldock)
- [Lifecycle](#lifecycle)
- [Resources](#resources)
- [Runtimes](#runtimes)
- [Models](#models)
- [Workloads](#workloads)
- [The workload session](#the-workload-session)
- [Protection](#protection)
- [Settings and data](#settings-and-data)
- [Events and analytics](#events-and-analytics)
- [Extending ModelDock](#extending-modeldock)
- [Exceptions](#exceptions)
- [Threading and asyncio](#threading-and-asyncio)

## Creating a ModelDock

```python
ModelDock(
    settings: Settings | None = None,
    *,
    resource_policy: ResourcePolicy | None = None,
    monitoring_interval: float | None = None,
    port: int | None = None,
    discover_runtimes: bool | None = None,
    data_dir: str | Path | None = None,
    dev_origins: tuple[str, ...] | None = None,
    capture_content: bool | None = None,
)
```

Creating the object is cheap and does not start a server or open the database. See
[Configuration](configuration.md) for every setting and how values are combined.

Use it as a context manager so resources are always released:

```python
with ModelDock() as dock:
    ...
# the server is stopped and the database closed here
```

Raises `ConfigurationError` if a value is invalid.

## Lifecycle

| Member | Description |
|---|---|
| `start(*, block=True, open_browser=False)` | Start monitoring and the dashboard. With `block=True` it runs until `Ctrl+C` or `stop()`. With `block=False` it runs in a background thread and returns once the server is listening. Raises `StartupError` if the port is busy. |
| `stop()` | Stop the server and monitoring. Safe to call more than once. |
| `close()` | `stop()` and close the database. Called automatically by `with`. |
| `initialize()` | Open storage without starting the server. Called for you when needed. |
| `url` | The dashboard address, e.g. `"http://127.0.0.1:8765"`. |
| `status()` | `DockStatus` with `state` (`stopped`, `starting`, `running`, `stopping`), `url`, `data_dir` and registered `runtimes`. |

```python
dock = ModelDock()
dock.start(block=False)
print(dock.status().state)      # LifecycleState.RUNNING
dock.close()
```

## Resources

| Method | Returns |
|---|---|
| `resources()` | The latest `ResourceSnapshot`: CPU, RAM, disk, GPUs, top processes, and `errors` explaining anything unavailable |
| `resource_history()` | In-memory snapshots, oldest first (up to `history_size`) |

```python
snap = dock.resources()
print(snap.cpu_percent, snap.ram_percent)
for gpu in snap.gpus:
    print(gpu.name, gpu.vram_used_bytes, gpu.vram_total_bytes)
print(snap.errors)              # e.g. {"gpu": "NVIDIA telemetry unavailable: ..."}
```

Values that could not be measured are `None`.

## Runtimes

| Method | Description |
|---|---|
| `check_runtimes()` | `list[RuntimeSnapshot]`: name, enabled, endpoint, capabilities, health, model count, latency, activity |
| `test_runtime(name)` | Probe now. Returns reachability, latency and model count. |
| `inspect_runtime(name)` | Version, endpoint, capabilities and **why** unsupported actions are unavailable |
| `connect_runtime(name)` | Start polling a runtime you disconnected. Remembered across restarts. |
| `disconnect_runtime(name)` | Stop polling it. Does not stop the runtime itself. Remembered. |
| `reconnect_runtime(name)` | Drop cached state and probe again |
| `set_runtime_endpoint(name, endpoint)` | Use another local address, e.g. `"http://127.0.0.1:11500"`. Remembered. |
| `register_adapter(adapter)` | Add a runtime adapter (custom, or a built-in with a token) |

Runtime names: `"ollama"`, `"llama.cpp"`, `"lmstudio"`, `"vllm"`, `"transformers"`.

## Models

| Method | Description |
|---|---|
| `inventory(runtime=None, loaded=None, search=None)` | `Inventory` with `models` and per-runtime `errors`. Filter by runtime, loaded state or name text. |
| `list_models()` | Shortcut for `inventory().models` |
| `inspect_model(runtime, model)` | Extra metadata the runtime provides (Ollama only today) |
| `model_workloads(runtime, model)` | Managed workloads that named this runtime and model |
| `load_model(runtime, model)` | Ask the runtime to load it. Raises `RuntimeOperationError` if unsupported or it fails. |
| `unload_model(runtime, model)` | Ask the runtime to unload it |
| `track_model(name, model)` | Register an in-process Transformers model so it appears in the inventory |
| `untrack_model(name)` | Remove it |

Each `InventoryEntry` includes `name`, `runtime`, `loaded`, `size_bytes`, `memory_bytes`,
`vram_bytes`, `parameter_size`, `quantization`, `family`, `format`, `context_length`,
`active_workloads`, `last_seen_loaded` and `last_used_at`. Unreported fields are `None`. See
[Model management](models.md).

## Workloads

### `workload(...)`: the recommended way

```python
dock.workload(
    name: str,
    *,
    model: str | None = None,
    runtime: str | None = None,
    priority: int = 0,
    timeout: float | None = None,
    ram_estimate: int | None = None,      # bytes
    vram_estimate: int | None = None,     # bytes
    request_id: str | None = None,
    metadata: dict[str, str] | None = None,
) -> WorkloadSession
```

Use it with `with`. Entering the block waits for admission (see [Protection](#protection)), then
marks the workload running. Leaving the block records the outcome:

| How the block ends | Recorded status |
|---|---|
| Normally | `completed` |
| `WorkloadCancelled` raised (from `check_cancelled()`) | `cancelled` |
| Any other exception | `failed` (only the exception **type** is stored) |

The exception still propagates to your code. ModelDock records it; it does not swallow it.

```python
with dock.workload("summarise", runtime="ollama", model="llama3",
                   priority=5, timeout=60, request_id="job-42",
                   metadata={"dataset": "news"}) as session:
    ...
```

- `priority`: higher starts first (with the default `queue_order="priority"`).
- `timeout`: seconds to wait for admission. `None` waits indefinitely.
- `request_id`, `metadata`: short labels for finding the run later. Never put prompts here.

### Manual control

For code that cannot use a `with` block:

| Method | Description |
|---|---|
| `register_workload(name, *, model, runtime, priority, ram_estimate, vram_estimate, request_id, metadata)` | Create a queued `Workload` and return it |
| `start_workload(workload_id)` | Mark it running. Does not wait; cannot jump ahead of workloads waiting in a `with` block. |
| `finish_workload(workload_id, status=WorkloadStatus.COMPLETED)` | Record the outcome |
| `cancel_workload(workload_id)` | Request cancellation (sets a flag; your code must check it) |
| `workloads(status=None)` | List managed workloads, optionally by status |
| `workload_logs(workload_id)` | The `LogEntry` list for one workload |

```python
w = dock.register_workload("batch-7", vram_estimate=2 * 1024**3)
dock.start_workload(w.id)
try:
    run_batch()
    dock.finish_workload(w.id)
except Exception:
    dock.finish_workload(w.id, WorkloadStatus.FAILED)
    raise
```

## The workload session

The object yielded by `with dock.workload(...) as session`.

| Member | Description |
|---|---|
| `id` | The workload ID |
| `check_cancelled()` | Raise `WorkloadCancelled` if someone pressed Cancel. Call it between steps. |
| `log(message, level="info")` | Add a log line. Common secret patterns are redacted. |
| `first_token()` | Record time to first token (first call only) |
| `set_tokens(input_tokens, output_tokens)` | Record token counts for analytics |
| `set_metadata(**labels)` | Add or update short string labels |
| `record_content(prompt=None, response=None)` | Store text **only if** `capture_content` is on. Returns whether anything was stored. Text is redacted. |

A typical generation loop:

```python
with dock.workload("chat", runtime="ollama", model="llama3") as s:
    s.record_content(prompt=prompt)            # no-op unless capture is enabled
    first = True
    for chunk in stream(prompt):
        if first:
            s.first_token()
            first = False
        s.check_cancelled()
        out.append(chunk)
    s.set_tokens(input_tokens=n_in, output_tokens=n_out)
    s.record_content(response="".join(out))
```

## Protection

| Method | Description |
|---|---|
| `configure_policy(policy, *, persist=True)` | Replace the resource policy. With `persist=True` it is saved to `settings.json`. |
| `check_admission(ram_estimate=None, vram_estimate=None)` | `Decision` for a hypothetical workload right now: `allowed`, `queued` or `rejected` with reasons. Changes nothing. |
| `protection()` | Current pressure, limits, queue and warnings |

```python
decision = dock.check_admission(vram_estimate=8 * 1024**3)
print(decision)       # includes the action and human-readable reasons
```

## Settings and data

| Method | Description |
|---|---|
| `settings` | The current `Settings` (read-only; frozen model) |
| `update_settings(**changes)` | Change live settings. Returns the new `Settings`. See [Configuration](configuration.md#changing-settings-while-running). |
| `purge_data(scope)` | Delete stored data. `scope` is one of `"history"`, `"events"`, `"content"`, `"logs"`, `"workloads"` (finished only). Returns rows removed. |

## Events and analytics

| Method | Description |
|---|---|
| `events(limit=100)` | Newest events first: runtime connected, policy changed, pressure warnings and more |
| `emit_event(type, message)` | Add your own event. Never include prompts or secrets. |
| `analytics(range="24h", *, model=None, runtime=None, status=None)` | Statistics over stored data. Ranges: `1h`, `6h`, `24h`, `7d`, `30d`, `all`. See [Analytics](analytics.md). |

## Extending ModelDock

| Method | Description |
|---|---|
| `register_adapter(adapter)` | Add a `RuntimeAdapter` subclass. See [Runtime integrations](runtimes.md#adding-a-runtime). |
| `register_hardware_provider(provider)` | Add a `GpuProvider`. See [Hardware](hardware.md#adding-another-gpu-vendor). |

## Exceptions

All inherit from `ModelDockError`, so `except ModelDockError` catches everything ModelDock raises.

```text
ModelDockError
├── ConfigurationError        invalid setting, or a setting that cannot change at runtime
├── StartupError              server could not start (for example, port in use)
├── StorageError              data directory or database problem
├── RuntimeOperationError     a runtime call failed or is unsupported
│   └── ModelNotFoundError    the runtime does not know that model
└── WorkloadError
    ├── QueueFullError        max_queue_length reached
    ├── ResourceRejectedError rejected by policy, or admission timed out
    └── WorkloadCancelled     raised by session.check_cancelled()
```

```python
from modeldock import QueueFullError, ResourceRejectedError

try:
    with dock.workload("eval", vram_estimate=20 * 1024**3, timeout=30):
        ...
except QueueFullError:
    print("Too many jobs waiting; try later")
except ResourceRejectedError as exc:
    print("Will not fit:", exc)
```

## Threading and asyncio

- The SDK is **synchronous** and thread-safe. `with dock.workload(...)` **blocks the calling
  thread** while it waits for admission.
- Inside an `asyncio` application, run blocking calls in a worker thread:

  ```python
  await asyncio.to_thread(run_job_with_modeldock)
  ```

- Do not call SDK methods from inside a running event loop on the loop's own thread; several
  methods use `asyncio.run` internally and will raise.
- Concurrency and queue limits apply **per `ModelDock` object**. Two separate Python processes
  each have their own queue.
