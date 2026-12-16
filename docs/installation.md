# Installation

## Requirements

- **Python 3.10 or newer.** Check with `python --version`.
- **pip**, which ships with Python.
- **Optional:** an NVIDIA GPU with its driver installed, for GPU and VRAM telemetry.
- **Optional:** one or more runtimes (see [Runtime integrations](runtimes.md)).

ModelDock installs its own dependencies: FastAPI, Uvicorn, httpx, Pydantic, psutil and
`nvidia-ml-py`. The dashboard is pre-built and included in the package, so **Node.js is not
needed** to use ModelDock.

## Install from PyPI (recommended)

### 1. Create a virtual environment

A virtual environment keeps ModelDock's dependencies separate from the rest of your system.

```bash
python -m venv .venv
source .venv/bin/activate          # macOS / Linux
# .venv\Scripts\Activate.ps1       # Windows PowerShell
```

### 2. Install

```bash
pip install modeldock-control
```

### 3. Verify

```bash
python -m modeldock --version      # prints: modeldock 1.0.0
python -c "import modeldock; print(modeldock.__version__)"
```

> **Package name vs import name.** Install `modeldock-control`, import `modeldock`. An unrelated
> PyPI project called `modeldock` uses the same import name; never install both in one
> environment. If `import modeldock` behaves unexpectedly, run `pip show modeldock` and uninstall
> it if present.

## GPU telemetry

GPU monitoring uses NVIDIA's NVML library, which is installed with the NVIDIA driver.

| Your machine | What you will see |
|---|---|
| NVIDIA GPU + driver | GPU use, VRAM, temperature, per-process VRAM where the OS allows |
| NVIDIA GPU, no driver | "Unavailable: NVML Shared Library Not Found" |
| AMD, Intel or Apple GPU | "Unavailable". You can add support with a [`GpuProvider`](hardware.md#adding-another-gpu-vendor). |
| No GPU | "Unavailable". Everything else works normally. |

To check NVML outside ModelDock, run `nvidia-smi`. If that fails, fix the driver first.

## Install from source

Use this to contribute or to run an unreleased version. You also need **Node.js 20+** and npm to
build the dashboard.

```bash
git clone <repository URL> modeldock
cd modeldock
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"            # editable install with test and lint tools

cd frontend
npm ci                             # exact dependency versions from package-lock.json
npm run build                      # writes the dashboard to src/modeldock/web/dist
cd ..

python -m modeldock
```

If you skip `npm run build`, the API works but the dashboard page returns "Not Found".

## Build a wheel

```bash
cd frontend && npm ci && npm run build && cd ..
python -m build                    # creates dist/*.whl and dist/*.tar.gz
pip install dist/modeldock_control-1.0.0-py3-none-any.whl
```

The wheel contains the built dashboard, so it can be installed on machines without Node.js.

## Upgrade

```bash
pip install --upgrade modeldock-control
```

Your data directory is kept. Database migrations run automatically on the next start. Read the
[Changelog](../CHANGELOG.md) before upgrading across major versions.

## Uninstall

```bash
pip uninstall modeldock-control
```

This removes the code but **not your data**. To delete everything ModelDock stored, also remove
the data directory (default `~/.modeldock`, or whatever you passed as `--data-dir`):

```bash
rm -rf ~/.modeldock                # Windows: Remove-Item -Recurse $HOME\.modeldock
```

Next: [Quick start](quickstart.md).
