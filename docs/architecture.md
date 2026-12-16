# Architecture

This page is for contributors and for anyone who wants to know how ModelDock works inside.

## Overview

```text
                ┌──────────────────────────── your Python process ────────────────────────────┐
                │                                                                              │
 your code ───► │  ModelDock (sdk/client.py)                                                   │
                │   ├── RuntimeManager ─── adapters: Ollama · llama.cpp · LM Studio · vLLM ·   │──► local runtimes
                │   │                       Transformers · your own                           │    (HTTP, loopback)
                │   ├── ResourceMonitor ── HardwareRegistry: host (psutil) + GPU providers     │
                │   │                       (NVML)                                             │
                │   ├── WorkloadManager ── admission policy · queue · sessions · detection     │
                │   ├── ModelInventory ─── merges models from all runtimes                     │
                │   ├── Database ───────── SQLite (WAL): events · workloads · logs · samples    │
                │   └── FastAPI app ────── REST + WebSocket ──► React dashboard (static files) │──► your browser
                │                                                                              │    (127.0.0.1)
                └──────────────────────────────────────────────────────────────────────────────┘
```

Everything runs in **one Python process**. There is no separate daemon, no database server and
no message broker. The SDK and the dashboard share the same objects, so they always agree.

## Package layout

| Module | Responsibility |
|---|---|
| `sdk/client.py` | `ModelDock`, the public facade. Wires everything together and owns configuration precedence. |
| `core/config.py` | `Settings` and `ResourcePolicy` (Pydantic, frozen, `extra="forbid"`) |
| `core/models.py` | Shared data models: `Workload`, `Event`, `ModelInfo`, `RuntimeSnapshot` |
| `core/errors.py` | The exception hierarchy |
| `core/prefs.py` | Reads and writes `settings.json` (mode `0600`) |
| `core/redact.py` | Secret-pattern redaction for logs and content |
| `adapters/base.py` | `RuntimeAdapter` ABC and `Capability` enum |
| `adapters/runtimes/` | One adapter per runtime; `http.py` holds the shared HTTP base |
| `adapters/manager.py` | Health cache, 5-second background watcher, connect/disconnect/test/inspect |
| `adapters/hardware/` | `GpuProvider` protocol, `HardwareRegistry`, NVIDIA provider, host metrics |
| `resources/` | `ResourceMonitor` (sampling thread, in-memory history) and `HistoryRecorder` (persistence and pruning) |
| `workloads/manager.py` | Registration, admission, the queue, `WorkloadSession` |
| `workloads/detection.py` | External and unknown workload detection |
| `policies/engine.py` | The admission decision (`Decision`) |
| `inventory/service.py` | Merged model inventory, load/unload |
| `analytics/service.py` | Statistics computed from stored data |
| `storage/` | SQLite access and versioned migrations |
| `security/` | Host and Origin checks, CSRF token, CSP and headers, body limit |
| `api/` | FastAPI routers, one per area |
| `lifecycle/server.py` | Starting and stopping Uvicorn in a thread |
| `web/dist/` | The built dashboard, shipped in the wheel |

## Data flow

### Monitoring

1. `ResourceMonitor` runs a background thread that samples every `monitoring_interval`.
2. Each sample collects host metrics (psutil) and asks each `GpuProvider` for GPU stats.
3. The snapshot is added to an in-memory ring buffer (`history_size`) and passed to listeners:
   - `PressureWatcher` emits warning events when near or over budget.
   - `HistoryRecorder` writes one sample every `persist_interval` and prunes old rows.
4. The WebSocket pushes the new snapshot to connected dashboards (throttled to 500 ms).

### A managed workload

1. `dock.workload(...)` registers a `queued` row in SQLite.
2. `WorkloadSession.__enter__` calls `wait_and_start`, which loops on the policy engine under a
   condition variable until the workload is allowed, rejected or times out.
3. While running, the monitor samples the owning PID and stores per-workload samples.
4. `__exit__` records the outcome and wakes waiting workloads.

### Runtime health

`RuntimeManager` probes every enabled adapter every 5 seconds, caches the result and emits events
only when state changes. Adapter errors are caught and reported as health, so one broken runtime
cannot affect the others.

## Storage

- SQLite in WAL mode, accessed through one connection guarded by a lock.
- Schema changes are numbered migrations in `storage/migrations.py`, applied on start.
- A database that fails to open is renamed `modeldock.db.corrupt-<time>` and replaced, so a
  corrupt file never prevents startup.
- Retention: events by count, samples by age and row cap, workloads until purged.

## Frontend

- React 18, TypeScript, Vite, Tailwind CSS, Radix UI primitives, Recharts.
- Built into `src/modeldock/web/dist` and served by FastAPI as static files.
- Talks to the API with `fetch` and one WebSocket. Reconnects with exponential backoff and resumes
  from the last event ID.
- Fetches the change token from `/api/session` and sends it on every mutation.

## Design decisions

| Decision | Reason |
|---|---|
| Single process, no daemon | Nothing to install or keep running; SDK and dashboard cannot disagree |
| SQLite | Zero setup, one file, easy to delete |
| Loopback only, no auth | Authentication done badly is worse than none; network isolation is simple and verifiable |
| Adapters declare capabilities | The UI can never offer an action the runtime cannot perform |
| `None` instead of estimates | A wrong number is worse than a missing one |
| Store exception type, not message | Messages often contain prompt text |
| Head-of-line blocking in the queue | Prevents large jobs from starving |

## Testing

| Suite | Location | What it covers |
|---|---|---|
| Unit | `tests/unit/` | Config, policy engine, redaction, prefs, adapters with mocked HTTP |
| Integration | `tests/integration/` | SDK and API end to end with a real SQLite database |
| Frontend unit | `frontend/src/**/*.test.ts(x)` | Vitest + Testing Library |
| End-to-end | `tests/e2e/` | Playwright against a real server and browser |

See [CONTRIBUTING.md](../CONTRIBUTING.md) for how to run them.
