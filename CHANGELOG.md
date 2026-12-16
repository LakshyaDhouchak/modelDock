# Changelog

## 1.0.0

- `--dev-origin` CLI flag (validated, exact origins only) for the documented hot-reload workflow;
  `MODELDOCK_DEV_HOSTS` for remote Vite dev hosts.

- One-page dashboard (Overview, Models, Workloads, Analytics, Protection) with dark and light themes,
  settings drawer, inspector drawers, chart/table toggles and automatic reconnect.
- Persistent resource history (SQLite, retention-pruned), trends and an analytics service.
- External and unknown workload detection, clearly labelled and never controllable.
- Per-workload CPU/RSS/VRAM measurement while running.
- Runtime test, inspect, reconnect, endpoint override, background health watcher.
- Settings persisted in `settings.json`; corrupt database or settings are set aside, not deleted.
- Opt-in, redacted content capture; data purge by scope.
- `GpuProvider` protocol and `register_hardware_provider`.
- Security: CSP, body-size limit, host/origin/WebSocket-origin checks, CSRF token.
- `python -m modeldock`, new docs, examples, Vitest and Playwright suites.

## 0.1.0
First alpha release, published as `modeldock-control`. Contains the phases below.
- Packaging: bundled dashboard, third-party licences, release workflow.

## 0.1.0.dev0
- Project foundation.

## Phase 2
- Lifecycle, SQLite persistence, typed errors and SDK methods.
- `status()` now returns `DockStatus` instead of a string.

## Phase 3
- Ollama, llama.cpp, LM Studio, vLLM and Transformers adapters.

## Phase 4
- CPU, RAM, disk, process and NVIDIA GPU monitoring.

## Phase 5
- Model inventory, details and token-protected load/unload.
- `GET /api/models` now returns `{models, errors}`.

## Phase 6
- Priority queue, workload lifecycle, logs, session metrics and cancellation.
- Database schema 2 (upgrades automatically; older builds cannot open it).

## Phase 7
- RAM/VRAM budgets, admission control, queue policies and pressure warnings.
- Fixed: queue limit ignored for pressure waits; manual start could jump the queue; a new
  reading could cancel a waiting workload; estimates too big for a smaller GPU waited forever;
  unreadable GPUs were ignored.

## Phase 8
- `GET /api/events`, `GET /api/protection/check` and a live `/api/ws` stream.
- `workload.queued` and `workload.cancel_requested` events.
- Versioned migrations. Database schema 3 (a backup is made first; older builds cannot open it).

## Phase 9
- Dashboard with live metrics, models, workloads, events and inspectors.

## Phase 10
- Runtime connect/disconnect and resource limits from the dashboard.
- Fixed: Disk meter opened the process list; Cancel was offered for other processes' workloads.

## Phase 11
- Security headers; wider secret redaction, now also applied to events.
- Faster workload lookups; dashboard batches refreshes. Playwright browser test.
