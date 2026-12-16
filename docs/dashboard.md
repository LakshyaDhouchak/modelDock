# Dashboard guide

Open the dashboard with `python -m modeldock`, or `dock.start()` from Python, then visit
http://127.0.0.1:8765.

The dashboard is one page with five tabs. Each tab has its own URL, so you can bookmark it:
`#overview`, `#models`, `#workloads`, `#analytics`, `#protection`.

## The header

Always visible at the top:

| Element | Meaning |
|---|---|
| Environment label | Short ID and Python version, or your `environment_name` |
| Status badge | **Healthy**, **Attention** (a warning, such as a runtime error or approaching a budget), **Critical** (over a budget) or **Starting** |
| Runtimes | Connected runtimes out of registered, e.g. `1/5 runtimes` |
| Live indicator | Green while the live connection is open. It reconnects automatically if the server restarts. |
| Telemetry age | When the last sample arrived. "Stale" means monitoring has stopped. |
| Theme toggle | Dark (default) or light. Remembered in your browser. |
| Settings (gear) | Opens the Settings drawer |

## Overview

Your machine at a glance.

- **Headline cards:** active workloads (with queued and detected counts), loaded models,
  connected runtimes, GPU use, VRAM, system RAM and CPU. Bars show the current value against
  your budget marker.
- **Resource utilization:** live CPU/RAM and GPU/VRAM charts. Choose *Live*, *1h*, *6h*, *24h* or
  *7d*. Live uses in-memory samples; the longer ranges use stored history, so they only cover time
  when ModelDock was running. Every chart has a **Table** toggle for exact values.
- **System details:** cores, CPU temperature, available RAM, disk use for the data folder, GPU
  temperature.
- **Top processes:** the busiest processes by CPU, RAM and VRAM. Command lines are never read.
- **Resource protection:** RAM and VRAM against budget, concurrency, queue, and the over-budget
  action. *Admission policy and checks* opens the Protection tab.
- **Runtimes, loaded models, recent workloads, warnings and events** appear as data exists.

If nothing is connected yet, the Overview explains which runtime to start instead of showing empty
charts.

## Models

Every model every connected runtime reports, in one table.

- **Filters:** runtime, loaded / not loaded, and a search box.
- **Columns:** name, runtime, loaded state, size, parameters, quantization, and active workloads.
  A dash means the runtime does not report that value.
- **Inspect** opens a drawer with the runtime's real metadata, the managed workloads that used
  this model, and **Load** / **Unload** buttons when the runtime supports them.
- **Unload asks for confirmation**, because another program may be using the model.

If a runtime fails to list models, its error appears above the table; other runtimes still show.

## Workloads

Every workload ModelDock knows about.

| Origin | Shown when | Cancel? |
|---|---|---|
| **Managed** | Your code wrapped it with the SDK | Yes |
| **External** | A runtime's API reports activity, or a runtime process is busy | No |
| **Unknown** | A process holds GPU memory that ModelDock cannot attribute | No |

- **Filters** by status and origin.
- **Columns:** name, origin, status, model, runtime, priority, queue time, duration, time to first
  token, tokens.
- **Select a row** to open the session inspector: a timeline (created → started → finished), the
  admission decision, logs, token counts, metadata, live CPU/RAM/VRAM of the owning process while
  it runs, and captured content if you enabled it.
- **Cancel** is shown only for managed workloads that are queued or running. A queued workload is
  removed immediately; a running one stops at its next `check_cancelled()`.

Each external and unknown row has a note explaining why ModelDock reports it.

## Analytics

Statistics from stored data, for *1h*, *6h*, *24h*, *7d*, *30d* or *all*, filterable by model,
runtime and status.

- Workload count and success rate
- Duration, queue time and time-to-first-token distributions (median and p95)
- Input and output tokens (only from workloads that called `set_tokens`)
- Breakdown by model and by runtime
- CPU, RAM, GPU and VRAM trends with peaks

Every chart has a Table toggle. If there is no data for a figure, it says so instead of drawing an
empty chart. See [Analytics](analytics.md).

## Protection

How ModelDock keeps your managed workloads within limits.

- **Current state:** RAM and VRAM measured against each budget, with warning margin.
- **Limits:** concurrency, queue length, budgets, per-workload caps, and what happens over budget
  or when telemetry is missing.
- **Admission check:** enter a RAM and/or VRAM estimate to see whether a workload would be
  allowed, queued or rejected **right now**, and why. Nothing is started.
- **Queue:** waiting workloads in the order they will start, with the reason each is waiting.
- **Warnings:** recent pressure events.

**Configure limits** opens the policy drawer. Changes apply to the next admission check and are
saved across restarts. See [Resource protection](protection.md).

## Settings drawer

Opened with the gear icon.

| Section | Contents |
|---|---|
| Monitoring | Sample interval, processes kept, how often samples are stored |
| History | Retention in days, events kept, how much is stored and since when |
| Privacy | Content capture switch (off by default) |
| Runtimes | Each runtime's endpoint, Test connection, Connect / Disconnect |
| Data | Delete history, events, captured content, logs or finished workloads |
| About | Version, host, port and data directory |

Every destructive action asks for confirmation first.

## Accessibility

- Every chart has a data table equivalent.
- All controls are reachable by keyboard; dialogs and drawers trap focus and close with `Esc`.
- Status is conveyed by text and icon, never by colour alone.
- Both themes meet WCAG AA contrast for text.
