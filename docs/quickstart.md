# Quick start

This guide takes you from a fresh install to a managed workload running inside a memory budget.
It assumes you have [installed ModelDock](installation.md).

## Step 1: Open the dashboard

```bash
python -m modeldock
```

You will see:

```text
ModelDock 1.0.0 on http://127.0.0.1:8765 (Ctrl+C to stop)
```

A browser tab opens. If it does not, open http://127.0.0.1:8765 yourself.

The **Overview** tab shows live CPU and RAM straight away. GPU panels fill in if you have an NVIDIA
GPU and driver.

## Step 2: Connect a runtime

ModelDock looks for runtimes at their standard addresses:

| Runtime | Address it checks | How to start it |
|---|---|---|
| Ollama | `http://127.0.0.1:11434` | `ollama serve` |
| LM Studio | `http://127.0.0.1:1234` | Developer tab → Start Server |
| llama.cpp | `http://127.0.0.1:8080` | `llama-server -m model.gguf` |
| vLLM | `http://127.0.0.1:8000` | `vllm serve <model>` |

Start one. Within about 5 seconds the header changes from "0/5 runtimes" to "1/5", and its models
appear in the **Models** tab. No restart is needed.

Running on a different port? Open **Settings** (gear icon) → *Runtime endpoints* and enter the
address. See [Runtime integrations](runtimes.md).

## Step 3: Run your first managed workload

Save this as `first_workload.py`:

```python
from modeldock import ModelDock

with ModelDock() as dock:
    dock.start(block=False)                  # serve the dashboard from this process
    print("Dashboard:", dock.url)

    with dock.workload("hello-modeldock", runtime="ollama", model="llama3") as session:
        session.log("Starting")
        session.check_cancelled()            # raises WorkloadCancelled if you click Cancel
        # ... call your model here ...
        session.set_tokens(input_tokens=12, output_tokens=40)
        session.log("Done")
```

Stop the `python -m modeldock` from Step 1 first (`Ctrl+C`), because both use port 8765. Then run
it:

```bash
python first_workload.py
```

Open the **Workloads** tab. You will see `hello-modeldock` as **Managed** with status
**Completed**, its duration, tokens, and the logs you wrote.

> **Why stop the first server?** Each `ModelDock` object serves its own dashboard on its port. To
> run both, give one a different port: `ModelDock(port=8766)`.

## Step 4: Add a memory budget

Tell ModelDock how much your job needs and what the machine may use:

```python
from modeldock import ModelDock, ResourcePolicy

policy = ResourcePolicy(
    max_concurrent_workloads=1,     # one job at a time
    max_ram_percent=80,             # keep system RAM under 80 %
    max_vram_percent=85,            # keep each GPU's VRAM under 85 %
)

with ModelDock(resource_policy=policy) as dock:
    dock.start(block=False)

    print(dock.check_admission(vram_estimate=6 * 1024**3))   # would a 6 GiB job fit now?

    with dock.workload("big-eval", vram_estimate=6 * 1024**3, timeout=300):
        ...                                                  # waits until it fits
```

If the job would push memory over budget, it **waits in the queue** instead of starting. With
`timeout=300` it raises `ResourceRejectedError` after five minutes rather than waiting forever.
You can also set limits in the dashboard under **Protection → Configure limits**. See
[Resource protection](protection.md).

## Step 5: Explore

- **Models**: Inspect a model, or load and unload it where the runtime supports that.
- **Analytics**: Success rate, latency, queue time and token counts over time.
- **Protection**: Current pressure, the queue, and a "would this be admitted?" checker.

## Runnable examples

The [`examples/`](../examples/) folder contains complete scripts:

| File | Shows |
|---|---|
| `quickstart.py` | Starting ModelDock and printing resources |
| `workload.py` | A managed workload with logs, tokens and cancellation |
| `policy.py` | Configuring and checking a resource policy |
| `track_model.py` | Registering an in-process Transformers model |
| `custom_adapter.py` | Adding a runtime ModelDock does not know |
| `content_capture.py` | Opting in to storing prompts and responses |

Run any of them with `python examples/<file>`.

Next: [Configuration](configuration.md).
