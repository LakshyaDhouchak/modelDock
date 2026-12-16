# Troubleshooting and FAQ

Find your symptom below. If it is not listed, see [Getting help](#getting-help).

## Starting

### `StartupError` / "address already in use"

Another program, often a second ModelDock, is using port 8765.

```bash
python -m modeldock --port 8766
```

Or in Python: `ModelDock(port=8766)`. To find what holds the port: `lsof -i :8765` (macOS/Linux)
or `netstat -ano | findstr 8765` (Windows).

### The dashboard page says "Not Found" or is blank

You are running from a source checkout without building the frontend:

```bash
cd frontend && npm ci && npm run build && cd ..
```

Packages installed with `pip install modeldock-control` already include the dashboard.

### The browser did not open

That is normal on headless machines and over SSH. Open the printed URL yourself. To stop
ModelDock trying, use `--no-open`.

### `ConfigurationError` on start

A setting is out of range or misspelled. The message names the field. Common causes:
`host="0.0.0.0"` (not allowed; see [Security](security.md)), `monitoring_interval` below 0.5,
or a `dev_origins` entry with a path or wildcard.

### "Cannot load settings.json"

The file is invalid JSON or has an unknown field. ModelDock still starts with defaults and reports
the problem. Fix or delete `<data_dir>/settings.json`.

## Runtimes

### A runtime shows as disconnected

1. Is it running? Try `curl http://127.0.0.1:11434/api/version` (Ollama) or the runtime's own
   address.
2. Is it on a different port? **Settings → Runtimes**, change the endpoint, then **Test
   connection**.
3. Did you disconnect it earlier? Disconnection is remembered. Click **Connect**.
4. Is it listening only on another interface? ModelDock connects to the address you give it;
   make sure the runtime listens there.

### LM Studio connects but lists nothing, or returns 401

- ModelDock needs **LM Studio 0.4.0 or newer**.
- If API authentication is on in LM Studio, register the adapter with your token. See
  [Runtimes → LM Studio](runtimes.md#lm-studio).

### The Load or Unload button is missing

The runtime does not support it: vLLM never, llama.cpp only in router mode, Transformers never.
**Inspect** the runtime to see the reason.

### Ollama or LM Studio activity is not shown

Neither has an API for requests in flight. ModelDock only shows activity when their process is
busy (at least 25% CPU), labelled **External**.

## Hardware

### GPU shows "Unavailable"

| Reason in the message | Fix |
|---|---|
| `NVML Shared Library Not Found` | Install the NVIDIA driver. Check `nvidia-smi` works. |
| `Driver Not Loaded` | Reboot or reload the driver. |
| `Insufficient Permissions` | Run as a user with GPU access. |
| (AMD / Intel / Apple GPU) | Not supported out of the box. See [adding a GPU vendor](hardware.md#adding-another-gpu-vendor). |

Inside Docker, start the container with `--gpus all` and the NVIDIA Container Toolkit.

### Per-process VRAM is blank on Windows

The Windows WDDM driver model usually does not report per-process GPU memory to NVML. Total VRAM
still works.

### CPU temperature is "Unavailable"

psutil only reads common Linux sensors. macOS and Windows do not expose them in a standard way.

## Workloads and protection

### My workload stays "queued" forever

Open **Protection** and look at the reason on the queue entry:

- **Concurrency limit:** `max_concurrent_workloads` jobs are running. Wait, or raise the limit.
- **Memory budget:** measured memory plus reservations plus your estimate exceeds the budget.
  Something else may be using memory; check **Top processes**.
- **Behind another workload:** a larger job at the front is waiting (head-of-line blocking).

Always set a `timeout` for unattended jobs so they fail instead of waiting forever.

### `QueueFullError`

`max_queue_length` workloads are already waiting. With `max_queue_length=0`, anything that
cannot start immediately raises this. Raise the limit or retry later.

### Cancel did not stop my running workload

Cancellation of a running workload only sets a flag. Your code must call
`session.check_cancelled()` between steps. See [Cancellation](workloads.md#cancellation).

### My workload has no CPU, RAM or VRAM figures

Per-workload usage is sampled only while it runs and while monitoring is active, so call
`dock.start()`. Very short workloads (under one `monitoring_interval`) may finish before a
sample is taken.

### `RuntimeError: asyncio.run() cannot be called from a running event loop`

You called a SDK method from async code. Run it in a thread:
`await asyncio.to_thread(dock.list_models)`. See [Threading](sdk.md#threading-and-asyncio).

## Storage

### "Storage unavailable" (HTTP 503) or `StorageError`

The data directory is not writable. Use another one: `--data-dir /path/you/can/write` or
`ModelDock(data_dir=...)`.

### Event `storage.recovered` at startup

The database file was corrupt (for example, after a power cut). ModelDock renamed it to
`modeldock.db.corrupt-<time>` and started a fresh one. Your old data is in that file if you need
it.

### The data directory is growing

Lower `history_retention_days` or `event_retention`, or purge data under **Settings → Data**.
Stored samples are capped at 200,000 rows regardless.

## Settings

### A change I made in the dashboard is lost after restart

Your code passes the same setting to `ModelDock(...)`. Code overrides the dashboard. See
[Precedence](configuration.md#precedence).

## Access

### I cannot open the dashboard from another computer

By design. Use an SSH tunnel: `ssh -L 8765:127.0.0.1:8765 you@machine`. See
[Security](security.md#accessing-modeldock-from-another-machine).

### Requests fail with "Origin not allowed" (403)

The browser page is served from an origin ModelDock does not trust, such as a frontend dev
server. Add it exactly: `python -m modeldock --dev-origin http://localhost:5173`.

### Requests fail with 403 "Missing or invalid token"

Changes need `X-ModelDock-Token`. Get it from `GET /api/session`. The token changes every time
ModelDock restarts. See [API authentication](api.md#authentication).

## FAQ

**Does ModelDock need a GPU?** No. Everything except GPU panels works without one.

**Does it work offline?** Yes. It never contacts the internet.

**Can it kill a runaway process?** No, by design. It never terminates processes it did not start.

**Does it slow down my models?** Monitoring at the default interval typically uses under 1% of
one CPU core. Probing runtimes every 5 s is a single lightweight HTTP request each.

**Can several of my scripts share one queue?** Limits apply per `ModelDock` object. Run your jobs
from one process (for example, a thread pool) to share a queue. Separate processes still see each
other's memory use through measurement.

**Where is my data?** `~/.modeldock` unless you set `data_dir`. See [Privacy](privacy.md).

**How do I reset everything?** Stop ModelDock and delete the data directory.

## Getting help

When asking for help, include:

- `python -m modeldock --version`, your OS and Python version
- Which runtimes and versions you use
- The output of `curl -s http://127.0.0.1:8765/api/health`
- The exact error message and what you expected

Never include prompts, tokens or captured content in a public report.
