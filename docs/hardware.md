# Hardware monitoring

ModelDock samples your machine every `monitoring_interval` seconds (default **2 s**) while it runs.

## What is measured

| Reading | Source | Platforms | Notes |
|---|---|---|---|
| CPU use, cores, threads | psutil | All | |
| CPU temperature | psutil | Linux (common sensors) | "Unavailable" elsewhere |
| System RAM used / total / available | psutil | All | |
| Disk use | psutil | All | The drive holding the data directory |
| Top processes (CPU, RAM) | psutil | All | Name and PID only. **Command lines are never read.** |
| GPU use, VRAM, temperature | NVML | NVIDIA | One entry per GPU |
| VRAM per process | NVML | NVIDIA | Often unavailable on Windows (WDDM driver model) |

## When something cannot be measured

The value is `None` in Python and `null` in the API, and the dashboard shows "Unavailable". The
reason is in the snapshot's `errors`:

```python
snap = dock.resources()
snap.errors
# {"gpu": "NVIDIA telemetry unavailable: NVML Shared Library Not Found"}
```

| Message | Meaning | Fix |
|---|---|---|
| `NVML Shared Library Not Found` | No NVIDIA driver, or no NVIDIA GPU | Install the driver; check `nvidia-smi` works |
| `Driver Not Loaded` | Driver installed but not running | Reboot, or reload the kernel module |
| `Insufficient Permissions` | NVML refused access | Run as a user with GPU access |

A failed reading never stops the others; CPU and RAM keep updating without a GPU.

## Live history and stored history

ModelDock keeps two kinds of history:

| | Live (in memory) | Stored (SQLite) |
|---|---|---|
| Used for | The **Live** chart | **1h, 6h, 24h, 7d** charts and analytics |
| Frequency | Every `monitoring_interval` (2 s) | Every `persist_interval` (10 s) |
| Size | `history_size` samples (900, about 30 min) | `history_retention_days` (14 days), capped at 200,000 rows |
| Survives restart | No | Yes |

Stored history only covers time ModelDock was running. Gaps are shown as gaps, not interpolated.

## Accessing resource data

```python
dock.resources()          # latest ResourceSnapshot
dock.resource_history()   # in-memory list, oldest first
```

HTTP: `GET /api/resources`, `GET /api/resources/history`, and
`GET /api/resources/trends?range=1h|6h|24h|7d|30d`. The WebSocket also pushes live `resources`
messages; see the [API reference](api.md#websocket).

## Performance cost

At the default 2-second interval ModelDock typically uses well under 1% of one CPU core. If you
need lower overhead, raise `monitoring_interval` or lower `process_limit`.

## Adding another GPU vendor

ModelDock ships only an NVIDIA provider. To support another vendor, implement the `GpuProvider`
protocol:

```python
from modeldock.adapters.hardware import GpuProvider
from modeldock.resources.models import GpuStats


class MyGpuProvider:
    source = "my-vendor"
    error: str | None = None
    process_gpu_percent: dict[int, float] = {}

    def sample(self) -> tuple[list[GpuStats], dict[int, int]]:
        """Return (GPUs, {pid: vram_bytes}). Use None for anything you cannot read."""
        try:
            gpus = read_my_vendor_gpus()           # your code
        except Exception as exc:
            self.error = f"my-vendor telemetry unavailable: {exc}"
            return [], {}
        self.error = None
        return gpus, {}

    def close(self) -> None:
        pass


dock.register_hardware_provider(MyGpuProvider())
```

Rules:

- **Never invent a value.** If you cannot read something, use `None`.
- Set `error` to a short human-readable reason when sampling fails; the dashboard shows it.
- `sample()` is called on the monitoring thread every interval, so keep it fast.
- Devices are numbered in the order providers are registered.
