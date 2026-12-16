# ModelDock documentation

ModelDock 1.0 is a local control center for language models: a Python SDK plus a web dashboard
that shows your hardware, your models and your workloads, and keeps your own jobs inside memory
budgets.

## Where to start

| If you want to… | Read |
|---|---|
| Understand what ModelDock is and is not | [Introduction](introduction.md) |
| Install it | [Installation](installation.md) |
| See it working in five minutes | [Quick start](quickstart.md) |
| Change ports, retention, limits or folders | [Configuration](configuration.md) |
| Fix something that is not working | [Troubleshooting](troubleshooting.md) |

## Guides

1. [Introduction](introduction.md): purpose, principles and the three kinds of workload
2. [Installation](installation.md): pip, virtual environments, from source, upgrading, uninstalling
3. [Quick start](quickstart.md): dashboard, first managed workload, first limit
4. [Configuration](configuration.md): every setting with defaults, limits and precedence
5. [Dashboard guide](dashboard.md): each tab and what its numbers mean
6. [Runtime integrations](runtimes.md): Ollama, llama.cpp, LM Studio, vLLM, Transformers, custom
7. [Hardware monitoring](hardware.md): what is measured, how, and adding a GPU vendor
8. [Model management](models.md): inventory, inspect, load and unload
9. [Workload management](workloads.md): managed, external and unknown workloads
10. [Resource protection](protection.md): admission, queueing and memory budgets
11. [Analytics](analytics.md): success rates, latency, tokens and trends

## Reference

12. [Python SDK reference](sdk.md)
13. [HTTP and WebSocket API reference](api.md)
14. [Architecture](architecture.md)

## Trust and operations

15. [Security](security.md)
16. [Privacy and data](privacy.md)
17. [Troubleshooting and FAQ](troubleshooting.md)
18. [Releasing](releasing.md) (maintainers)
19. [Roadmap](roadmap.md)
20. [Contributing](../CONTRIBUTING.md)

## Conventions used in these docs

- **Bytes everywhere.** Every memory estimate and measurement in the SDK and API is in bytes.
  `4 * 1024**3` is 4 GiB.
- **`null` / `None` means "not measured".** ModelDock never fills in a guess. When a value is
  missing, the dashboard shows "Unavailable" and, where known, the reason.
- **"Your code"** means the Python process that created the `ModelDock` object.
- Shell examples use `bash`. On Windows PowerShell, replace `source .venv/bin/activate` with
  `.venv\Scripts\Activate.ps1`.
