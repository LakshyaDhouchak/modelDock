# Resource protection

Resource protection keeps **your managed workloads** from exhausting RAM or VRAM. Before a
workload starts, ModelDock decides whether to **allow** it, **queue** it, or **reject** it.

It does not control anything else on your machine. It never kills a process or unloads a model.

## A worked example

You have a 24 GiB GPU. Something else already uses 10 GiB. Your budget is 85%.

```text
Budget:         85 % of 24 GiB             = 20.4 GiB
Already used:   10 GiB (measured)
Reserved:        0 GiB (no managed workloads running)
Your estimate:   8 GiB
Projected:      10 + 0 + 8                 = 18 GiB   ≤ 20.4  →  ALLOW
```

A second 8 GiB workload arrives while the first is still running:

```text
Projected:      10 + 8 (reserved) + 8      = 26 GiB   > 20.4  →  QUEUE
```

It waits until the first finishes, then starts.

## Setting the policy

```python
from modeldock import ModelDock, ResourcePolicy

policy = ResourcePolicy(
    max_concurrent_workloads=2,
    max_queue_length=20,
    max_ram_percent=80,
    max_vram_percent=85,
    warning_margin_percent=10,
    max_workload_vram_bytes=16 * 1024**3,   # reject any single job estimating > 16 GiB
    on_pressure="queue",                    # or "reject"
    on_unknown_telemetry="allow",           # or "reject"
    queue_order="priority",                 # or "fifo"
)

dock = ModelDock(resource_policy=policy)        # at construction
dock.configure_policy(policy)                   # or later; saved by default
```

Or in the dashboard: **Protection → Configure limits**. Every field is described in
[Configuration](configuration.md#resource-policy).

## How a decision is made

Checks run in this order. The first one that fails decides.

1. **Per-workload cap.** If `ram_estimate` > `max_workload_ram_bytes` (or VRAM likewise):
   **reject**. Waiting would never help.
2. **Queue length.** If the workload would have to wait and `max_queue_length` workloads are
   already waiting: **reject** with `QueueFullError`. With `max_queue_length=0`, anything that
   cannot start immediately is rejected.
3. **Concurrency.** If `max_concurrent_workloads` managed workloads are running: **queue**.
4. **Memory.** For RAM, and for each GPU, compute:

   ```text
   projected = measured now + estimates of running managed workloads + this estimate
   ```

   If projected exceeds the budget: **queue**, or **reject** with `on_pressure="reject"`.
5. **Unknown telemetry.** If memory cannot be measured (for example, no NVML): **allow with a
   warning**, or **reject** with `on_unknown_telemetry="reject"`.
6. Otherwise: **allow**.

## Things that surprise people

**Estimates are yours.** ModelDock does not guess how much memory a model needs. Without an
estimate, a workload is only held back when usage is *already* at the budget.

**Reservations double-count on purpose.** A running workload's estimate stays reserved even after
its memory shows up in the measurement. This errs towards waiting rather than running out of
memory.

**Head-of-line blocking.** A large workload at the front of the queue holds back smaller ones
behind it. Without a `timeout` it can wait indefinitely; set one for unattended jobs.

**Multiple GPUs.** A VRAM estimate must fit the **tightest** GPU's budget, because ModelDock does
not know which GPU your job will use. If any GPU cannot be read, telemetry counts as unknown.

**Other programs count.** External and unknown workloads are not controlled, but their memory is
part of "measured now", so they affect your workloads' admission.

**Limits are per `ModelDock` object.** Two Python processes each have their own queue and
concurrency count. Their memory use is still visible to each other through measurement.

**`start_workload()` cannot jump the queue.** Manually started workloads do not overtake
workloads already waiting in a `with` block.

## Timeouts and errors

```python
from modeldock import QueueFullError, ResourceRejectedError

try:
    with dock.workload("eval", vram_estimate=8 * 1024**3, timeout=300):
        ...
except QueueFullError:
    ...        # too many workloads waiting
except ResourceRejectedError:
    ...        # over a per-workload cap, on_pressure="reject", or timed out waiting
```

## Asking "would this fit?"

```python
decision = dock.check_admission(ram_estimate=4 * 1024**3, vram_estimate=8 * 1024**3)
print(decision)   # the action (allow / queue / reject) and human-readable reasons
```

Nothing is registered or started. The dashboard's **Protection → Admission check** does the same.
Use it before loading a large model by hand.

## Warnings

When RAM or VRAM comes within `warning_margin_percent` of a budget, ModelDock emits a pressure
warning event and the header changes to **Attention**. Above the budget it shows **Critical**.
Warnings require monitoring to be running (`dock.start()`).

## Persistence

Policies set in the dashboard, through `PUT /api/protection/policy`, or with
`configure_policy(policy)` are saved to `settings.json` and survive restarts. Pass
`persist=False` to `configure_policy` for a temporary change. A policy passed to
`ModelDock(resource_policy=...)` always wins at startup.

## HTTP

| Method and path | Purpose |
|---|---|
| `GET /api/protection` | Current pressure, limits, queue, warnings |
| `GET /api/protection/check?ram_estimate=&vram_estimate=` | Admission decision (bytes) |
| `PUT /api/protection/policy` | Replace the **whole** policy (token required). Missing fields reset to defaults. |
