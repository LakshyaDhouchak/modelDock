# Configuration

ModelDock works with no configuration. This page lists every setting for when you need to change
something.

## Three ways to configure

### 1. Command line (dashboard only)

```bash
python -m modeldock [--port PORT] [--data-dir DIR] [--no-open] [--dev-origin ORIGIN] [--version]
```

| Flag | Default | Meaning |
|---|---|---|
| `--port` | `8765` | Port to listen on |
| `--data-dir` | `~/.modeldock` | Folder for the database and `settings.json` |
| `--no-open` | off | Do not open a browser tab on start |
| `--dev-origin` | none | Also trust this exact browser origin. Repeatable. For frontend development only. |
| `--version` | | Print the version and exit |

### 2. Python

Pass keyword arguments, a `Settings` object, or both:

```python
from modeldock import ModelDock, ResourcePolicy, Settings

dock = ModelDock(port=8766, data_dir="./md-data", monitoring_interval=1)

settings = Settings(port=8766, history_retention_days=30, process_limit=25)
dock = ModelDock(settings, resource_policy=ResourcePolicy(max_ram_percent=75))
```

Keyword arguments available directly on `ModelDock(...)`: `settings`, `resource_policy`,
`monitoring_interval`, `port`, `discover_runtimes`, `data_dir`, `dev_origins`,
`capture_content`. Anything else goes in a `Settings` object.

### 3. The dashboard

**Settings** (gear icon) and **Protection → Configure limits** change settings while ModelDock
runs. Those changes are saved to `settings.json` in the data directory and reused on the next
start.

## Precedence

When the same setting comes from several places, the later one wins:

```text
built-in defaults  <  settings.json (dashboard changes)  <  Settings(...) object  <  ModelDock(...) keyword arguments
```

In practice: **code beats the dashboard.** If you pass `port=8766` in code, changing the port
elsewhere has no effect for that program. If a dashboard change seems to be ignored on restart,
check whether your code sets the same value.

## All settings

Invalid values raise `ConfigurationError` at construction, with the field and reason.

### Server

| Setting | Type | Default | Allowed | Notes |
|---|---|---|---|---|
| `host` | str | `"127.0.0.1"` | `"127.0.0.1"`, `"localhost"` | Other values are rejected on purpose. See [Security](security.md). |
| `port` | int | `8765` | 1–65535 | |
| `dev_origins` | tuple[str] | `()` | Exact `http(s)://host[:port]` | Extra browser origins to trust. No wildcards or paths. |
| `environment_name` | str | `""` | up to 64 chars | Label shown in the dashboard header, such as "workstation". |

### Monitoring and history

| Setting | Type | Default | Allowed | Notes |
|---|---|---|---|---|
| `monitoring_interval` | float (s) | `2` | 0.5–60 | How often resources are sampled |
| `history_size` | int | `900` | 1–10,000 | Samples kept in memory for live charts (900 × 2 s = 30 min) |
| `persist_interval` | float (s) | `10` | 1–600 | How often a sample is written to the database |
| `history_retention_days` | int | `14` | 1–365 | Stored samples older than this are deleted |
| `process_limit` | int | `15` | 1–100 | Top processes kept per sample |
| `event_retention` | int | `5000` | 100–1,000,000 | Newest events kept; older are deleted |

### Runtimes

| Setting | Type | Default | Notes |
|---|---|---|---|
| `discover_runtimes` | bool | `True` | Register the built-in adapters. Set `False` to register only your own. |
| `runtime_endpoints` | dict[str, str] | `{}` | Override addresses, e.g. `{"ollama": "http://127.0.0.1:11500"}` |
| `disabled_runtimes` | tuple[str] | `()` | Runtimes you have disconnected; they are not polled |

### Privacy

| Setting | Type | Default | Notes |
|---|---|---|---|
| `capture_content` | bool | `False` | Allow `session.record_content()` to store prompt and response text. See [Privacy](privacy.md). |

### Storage

| Setting | Type | Default | Notes |
|---|---|---|---|
| `data_dir` | path | `~/.modeldock` | Must be writable. Holds `modeldock.db` and `settings.json`. |

### Resource policy

Set with `ResourcePolicy(...)`. Full explanation in [Resource protection](protection.md).

| Field | Type | Default | Allowed | Meaning |
|---|---|---|---|---|
| `max_concurrent_workloads` | int | `2` | ≥ 1 | Managed workloads running at once |
| `max_queue_length` | int | `20` | ≥ 0 | Workloads allowed to wait. `0` means never wait. |
| `max_ram_percent` | float | `80` | 0–100 | System RAM budget |
| `max_vram_percent` | float | `85` | 0–100 | Per-GPU VRAM budget |
| `warning_margin_percent` | float | `10` | 0–50 | Warn this many points before a budget |
| `max_workload_ram_bytes` | int or None | `None` | > 0 | Reject any single workload estimating more RAM |
| `max_workload_vram_bytes` | int or None | `None` | > 0 | Reject any single workload estimating more VRAM |
| `on_pressure` | str | `"queue"` | `"queue"`, `"reject"` | What to do when over budget |
| `on_unknown_telemetry` | str | `"allow"` | `"allow"`, `"reject"` | What to do when memory cannot be measured |
| `queue_order` | str | `"priority"` | `"priority"`, `"fifo"` | How waiting workloads are ordered |

## Changing settings while running

These can be changed without a restart, from the dashboard, the API, or Python:

```python
dock.update_settings(monitoring_interval=1, history_retention_days=30, capture_content=False)
dock.configure_policy(ResourcePolicy(max_concurrent_workloads=4))
dock.set_runtime_endpoint("ollama", "http://127.0.0.1:11500")
```

Live-changeable: `monitoring_interval`, `history_retention_days`, `event_retention`,
`persist_interval`, `process_limit`, `capture_content`, `environment_name` (dashboard/API), the
resource policy, runtime endpoints and connected/disconnected runtimes.

`port`, `host`, `data_dir` and `dev_origins` need a restart. Passing them to `update_settings`
raises `ConfigurationError: Cannot change at runtime: ...`.

## The `settings.json` file

Located at `<data_dir>/settings.json` and created with owner-only permissions (`0600`) where the
OS supports it. It contains only values you changed, for example:

```json
{
  "resource_policy": { "max_concurrent_workloads": 1, "max_ram_percent": 75 },
  "monitoring_interval": 1,
  "disabled_runtimes": ["vllm"]
}
```

You may edit it while ModelDock is stopped. If the file is unreadable or invalid, ModelDock starts
with defaults and reports the problem instead of failing. To reset everything, delete the file.

## Loading settings from a file of your own

```python
from pathlib import Path
from modeldock import ModelDock, Settings

dock = ModelDock(Settings.from_file(Path("modeldock.json")))
```

The file uses the same field names as the tables above. Unknown fields are rejected, so typos are
caught.
