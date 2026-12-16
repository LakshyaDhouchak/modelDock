# Analytics

Analytics summarise what your workloads did and what your machine went through. They are
**computed on request from stored data**. Nothing is estimated, sampled or sent anywhere.

## Getting analytics

```python
a = dock.analytics("7d")
a = dock.analytics("24h", model="llama3", runtime="ollama")

from modeldock import WorkloadStatus

a = dock.analytics("30d", status=WorkloadStatus.FAILED)
```

HTTP: `GET /api/analytics?range=7d&model=llama3&runtime=ollama&status=failed`

In the dashboard: the **Analytics** tab, with the same range and filters.

## Ranges

`1h`, `6h`, `24h` (default), `7d`, `30d`, `all`.

Ranges cover the time ModelDock was running, limited by `history_retention_days` for resource
trends. Finished workloads are kept until you purge them.

## What is reported

| Figure | Source | Notes |
|---|---|---|
| Workload count by status | Managed workloads | Completed, failed, cancelled, still running |
| Success rate | Managed workloads | completed ÷ (completed + failed + cancelled) |
| Duration (median, p95) | `started_at` → `finished_at` | Finished workloads only |
| Queue time (median, p95) | `created_at` → `started_at` | How long admission made you wait |
| Time to first token | `session.first_token()` | Only workloads that called it |
| Input / output tokens | `session.set_tokens()` | Only workloads that called it |
| Per-model and per-runtime breakdown | `model` and `runtime` you passed | Workloads without them are grouped as unspecified |
| CPU, RAM, GPU, VRAM trends and peaks | Stored resource samples | Every `persist_interval` |

External and unknown workloads are observations, not records, so they are not included in
workload statistics. Their effect still shows in the resource trends.

## When there is no data

A figure with no data is `None` in Python, `null` in the API, and the dashboard says "No data
for this range" instead of drawing an empty or zero chart. For example, token charts stay empty
until your code calls `set_tokens`.

## Getting better analytics

- Always pass `runtime=` and `model=` to `dock.workload(...)` so breakdowns are meaningful.
- Call `session.first_token()` when the first output arrives.
- Call `session.set_tokens(...)` before the block ends.
- Use `metadata` and `request_id` to find specific runs in the Workloads tab.

## Exporting

Every analytics chart has a **Table** toggle. The full data is also available as JSON from
`GET /api/analytics`, which you can save with `curl` or process in Python:

```python
import json

print(json.dumps(dock.analytics("7d").model_dump(mode="json"), indent=2))
```
