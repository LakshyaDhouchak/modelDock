# Privacy and data

## Summary

- **Nothing leaves your machine.** No telemetry, analytics beacons, crash reports or update
  checks. The only outbound connections go to the runtime addresses you configure, which are on
  this machine.
- **Prompts and responses are not stored** unless you turn on content capture and your code
  explicitly passes text.
- **You can delete everything** at any time.

## What is stored

Everything lives in the data directory: `~/.modeldock` by default, or `--data-dir` / `data_dir=`.

| File / table | Contents | Kept for |
|---|---|---|
| `settings.json` | Settings you changed from the dashboard or SDK | Until you change or delete it |
| `modeldock.db` → events | Runtime connected or disconnected, settings changed, pressure warnings, model loads | Newest `event_retention` (5,000) |
| `modeldock.db` → workloads | Name, status, timing, model, runtime, priority, estimates, tokens, metadata, error **type** | Until you purge them |
| `modeldock.db` → logs | Lines your code passed to `session.log()` | With their workload |
| `modeldock.db` → samples | CPU, RAM, disk, GPU, VRAM, top process **names and PIDs** | `history_retention_days` (14), max 200,000 rows |
| `modeldock.db` → content | Prompt and response text, **only with capture on** | Until you purge it |

## What is never stored

- Process command lines (they can contain secrets; ModelDock does not read them)
- Exception messages from failed workloads (only the type, such as `ValueError`)
- Runtime API tokens
- Prompts and responses, unless you opt in
- Anything about you: no user IDs, machine fingerprints or usage statistics

## Content capture

Off by default. To store prompt and response text, **both** must be true:

1. Content capture is on: `ModelDock(capture_content=True)`, `dock.update_settings(capture_content=True)`,
   or **Settings → Privacy** in the dashboard.
2. Your code calls `session.record_content(prompt=..., response=...)`.

```python
with ModelDock(capture_content=True) as dock:
    with dock.workload("chat") as s:
        stored = s.record_content(prompt="Hello", response="Hi there")
        print(stored)   # True only because capture is on
```

Captured text:

- passes through redaction of common secret patterns (API keys, bearer tokens);
- is stored as a separate log level, so it can be deleted on its own;
- is shown only in that workload's inspector.

Turning capture **off** stops new content being stored. It does not delete content already
captured; purge it with the `content` scope.

## Retention and deletion

```python
dock.update_settings(history_retention_days=7)   # keep less history

dock.purge_data("content")     # captured prompts and responses
dock.purge_data("logs")        # all workload logs, including content
dock.purge_data("history")     # stored resource samples
dock.purge_data("events")      # the event log
dock.purge_data("workloads")   # finished workloads and their logs and samples
```

The same actions are under **Settings → Data** in the dashboard, each with a confirmation.

To remove everything, stop ModelDock and delete the data directory.

## Shared machines

Anyone who can run programs on the same computer can read the API and the data directory (if
file permissions allow). Do not use ModelDock on a machine shared with people who should not see
your workload names, metadata or captured content.
