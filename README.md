# ModelDock

**Your local AI environment. One control center.**

ModelDock is a Python library with a built-in web dashboard for people who run language models
on their own machine. It answers three everyday questions:

1. **What is my hardware doing?** Live CPU, RAM, disk and NVIDIA GPU/VRAM use, with history.
2. **What models do I have, and which are loaded?** One inventory across Ollama, llama.cpp,
   LM Studio, vLLM and in-process Hugging Face Transformers.
3. **What is running, and will the next job fit?** A record of every workload, plus memory
   budgets that queue or reject your own jobs before they exhaust RAM or VRAM.

It is **local-first**: it listens on `127.0.0.1` only, has no accounts, sends no telemetry and
never contacts the internet.

---

## Contents

- [Requirements](#requirements)
- [Install](#install)
- [Start the dashboard](#start-the-dashboard)
- [Use it from Python](#use-it-from-python)
- [What ModelDock will and will not do](#what-modeldock-will-and-will-not-do)
- [Support matrix](#support-matrix)
- [Security in one paragraph](#security-in-one-paragraph)
- [Documentation](#documentation)
- [License](#license)

## Requirements

| Requirement | Detail |
|---|---|
| Python | 3.10, 3.11, 3.12 or 3.13 |
| Operating system | Linux, macOS or Windows |
| GPU telemetry (optional) | An NVIDIA GPU and driver. Without one, GPU panels say "Unavailable". |
| A runtime (optional) | Ollama, llama.cpp, LM Studio 0.4.0+, vLLM, or Transformers in your own process |

No runtime is required to start ModelDock. It will tell you what to start.

## Install

```bash
pip install modeldock-control
```

> **Name check.** The package you install is `modeldock-control`; the name you import is
> `modeldock`. There is an unrelated project on PyPI called `modeldock` that uses the same import
> name. Do not install both in the same environment.

We recommend a virtual environment:

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install modeldock-control
```

## Start the dashboard

```bash
python -m modeldock
```

ModelDock prints its address and opens a browser tab at **http://127.0.0.1:8765**. Press
`Ctrl+C` to stop it.

Common options:

```bash
python -m modeldock --port 8766          # use another port
python -m modeldock --no-open            # do not open a browser tab
python -m modeldock --data-dir ./md-data # keep data somewhere other than ~/.modeldock
python -m modeldock --version
```

On startup it checks the standard local addresses of each runtime (Ollama `11434`, LM Studio
`1234`, llama.cpp `8080`, vLLM `8000`). Anything that is running appears as connected; nothing
else is required.

## Use it from Python

The SDK is the primary interface. The dashboard reads the same data.

```python
from modeldock import ModelDock

with ModelDock() as dock:
    dock.start(block=False)                       # dashboard runs in the background

    with dock.workload(
        "nightly-eval",
        runtime="ollama",
        model="llama3",
        vram_estimate=4 * 1024**3,                # 4 GiB: your estimate, in bytes
        timeout=120,                              # give up waiting for a slot after 2 min
    ) as session:
        session.check_cancelled()                 # honour Cancel from the dashboard
        session.first_token()                     # records time to first token
        session.set_tokens(input_tokens=12, output_tokens=40)
```

What this gives you:

- The job **waits** if the concurrency limit or memory budget would be exceeded, instead of
  crashing your machine.
- It shows up in the **Workloads** tab with its status, timing, tokens and resource peaks.
- It can be **cancelled** from the dashboard; your code sees that at `check_cancelled()`.
- The outcome (completed, failed or cancelled) is **recorded** for analytics.

More in the [Quick start](docs/quickstart.md) and the [SDK reference](docs/sdk.md). Runnable
scripts live in [`examples/`](examples/).

## What ModelDock will and will not do

| ModelDock will | ModelDock will not |
|---|---|
| Measure and show real values, or say "Unavailable" and why | Estimate or invent a number it did not measure |
| Queue, limit and cancel workloads **your code wraps** with the SDK | Control, kill or throttle processes it did not start |
| Show activity it can observe in runtimes, labelled *External* or *Unknown* | Pretend it can cancel those |
| Load and unload models when the runtime supports it, after you ask | Unload a model or stop a process on its own |
| Store events, workload metadata and resource history on this machine | Store prompts or responses unless you explicitly opt in |

## Support matrix

| Runtime | List models | Load / unload | Activity seen |
|---|---|---|---|
| Ollama | Yes | Yes | Busy process only |
| llama.cpp (`llama-server`) | Yes | Router mode only | Yes (`/slots`) |
| LM Studio 0.4.0+ | Yes | Yes | Busy process only |
| vLLM | Yes | No | Yes (`/metrics`) |
| Transformers (in process) | Models you register | No | Your managed workloads |

| Hardware | Status |
|---|---|
| CPU, RAM, disk, processes | All platforms (psutil) |
| NVIDIA GPU, VRAM, temperature | Supported (NVML) |
| AMD, Intel, Apple GPUs | Not shipped. Add one with a [`GpuProvider`](docs/hardware.md#adding-another-gpu-vendor). |

## Security in one paragraph

ModelDock has **no login**. It protects itself by only listening on this machine, rejecting
requests whose `Host` or `Origin` is not its own, and requiring a per-process token for every
change. That stops websites in your browser from talking to it. It does **not** stop other users
or programs on the same computer, so do not run it on a shared machine. Remote access is
deliberately unsupported; use an SSH tunnel. Details: [Security](docs/security.md).

## Documentation

Start at the [documentation index](docs/index.md). Highlights:

- [Quick start](docs/quickstart.md): from install to your first managed workload
- [Configuration](docs/configuration.md): every setting, its default and its limits
- [Python SDK reference](docs/sdk.md)
- [HTTP API reference](docs/api.md)
- [Troubleshooting](docs/troubleshooting.md)
- [Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md)

## License

Apache License 2.0. See [LICENSE](LICENSE) and [THIRD_PARTY_LICENSES.txt](THIRD_PARTY_LICENSES.txt).
