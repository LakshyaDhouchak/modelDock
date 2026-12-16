# Runtime integrations

A **runtime** is the program that serves your models. ModelDock connects to each runtime through an
**adapter**, which declares only what that runtime genuinely supports.

## Supported runtimes

| Runtime | Name in SDK | Default address | List models | Load / unload | Activity |
|---|---|---|---|---|---|
| Ollama | `ollama` | `http://127.0.0.1:11434` | Yes | Yes | Busy process only |
| llama.cpp (`llama-server`) | `llama.cpp` | `http://127.0.0.1:8080` | Yes | Router mode only | Yes, from `/slots` |
| LM Studio 0.4.0+ | `lmstudio` | `http://127.0.0.1:1234` | Yes | Yes | Busy process only |
| vLLM | `vllm` | `http://127.0.0.1:8000` | Yes | No | Yes, from `/metrics` |
| Hugging Face Transformers | `transformers` | In your process | Models you register | No | Your managed workloads |

"Busy process only" means the runtime has no API for in-flight requests, so ModelDock reports
external activity only when the runtime's process uses at least 25% CPU.

## How connection works

1. On start, ModelDock registers every built-in adapter (unless `discover_runtimes=False`).
2. A background check probes each enabled runtime **every 5 seconds**.
3. When a runtime appears or disappears, ModelDock emits a `runtime.connected` or
   `runtime.disconnected` event. It only records changes, so a runtime that stays down does not
   flood the event log.
4. A runtime that is not running simply shows as disconnected. That is not an error.

You can start and stop runtimes at any time; no ModelDock restart is needed.

## Ollama

Start it with `ollama serve`. ModelDock lists every pulled model, shows which are loaded (from
`/api/ps`), and can load and unload them. **Inspect** shows Ollama's model details, such as
family, parameters, quantization and context length.

## llama.cpp

Start `llama-server`. ModelDock lists the model(s) it serves and reads per-slot activity from
`/slots`, so concurrent requests appear as external workloads.

Load and unload are available only when `llama-server` runs in **router mode** (several models
behind one server). In single-model mode the model is fixed for the server's lifetime, and the
inspector says so.

## LM Studio

Requires **LM Studio 0.4.0 or newer**. In LM Studio, open the Developer tab and start the server.
ModelDock lists downloaded models, shows which are loaded, and can load and unload them.

If you enabled API authentication in LM Studio, register the adapter with your token:

```python
from modeldock import ModelDock
from modeldock.adapters.runtimes.lmstudio import LMStudioAdapter

dock = ModelDock()
dock.register_adapter(LMStudioAdapter("http://127.0.0.1:1234", token="your-lm-studio-token"))
```

The token is held in memory only and never written to disk or logs.

## vLLM

Start `vllm serve <model>`. ModelDock lists the served model and reads running and waiting
request counts from vLLM's Prometheus `/metrics`, so load shows up as external activity.

vLLM loads its model at server start, so ModelDock offers no load or unload.

## Transformers (in process)

Transformers models live inside your own Python process, so there is no server to probe. Register
them so they appear in the inventory and your workloads can name them:

```python
from transformers import AutoModelForCausalLM
from modeldock import ModelDock

model = AutoModelForCausalLM.from_pretrained("gpt2")

with ModelDock() as dock:
    dock.track_model("gpt2", model)          # appears under runtime "transformers"
    dock.start(block=False)
    with dock.workload("generate", runtime="transformers", model="gpt2"):
        ...
    dock.untrack_model("gpt2")
```

ModelDock reads parameter count, dtype and device from the object itself. It does not import
`transformers` unless you track a model. See `examples/track_model.py`.

## Using a different address

If a runtime listens elsewhere on this machine, change its endpoint in any of these ways:

- Dashboard: **Settings → Runtimes → endpoint → Save**
- Python: `dock.set_runtime_endpoint("ollama", "http://127.0.0.1:11500")`
- Configuration: `Settings(runtime_endpoints={"ollama": "http://127.0.0.1:11500"})`

The endpoint must be an `http://` or `https://` URL. Changes are remembered in `settings.json`.

## Connect, disconnect, test, inspect

| Action | Effect |
|---|---|
| **Test connection** | Probe now: reachable or not, latency, model count |
| **Inspect** | Version, endpoint, capabilities, and the reason for anything unsupported |
| **Disconnect** | Stop polling. The runtime keeps running. Remembered across restarts. |
| **Connect** | Resume polling |
| **Reconnect** | Clear cached state and probe again |

The same actions are available as `test_runtime`, `inspect_runtime`, `disconnect_runtime`,
`connect_runtime` and `reconnect_runtime`.

## Adding a runtime

Subclass `RuntimeAdapter`, declare its real capabilities, and register it:

```python
from datetime import datetime, timezone

from modeldock import ModelDock
from modeldock.adapters.base import Capability, RuntimeAdapter
from modeldock.core.models import ConnectionState, ModelInfo, RuntimeHealth


class MyRuntime(RuntimeAdapter):
    name = "my-runtime"
    description = "Example in-house model server"
    capabilities = frozenset({Capability.LIST_MODELS})
    limitations = ("Loading is managed by the server's own config file.",)

    async def health(self) -> RuntimeHealth:
        # Probe your server here. Report failures as ERROR or DISCONNECTED; do not raise.
        return RuntimeHealth(state=ConnectionState.CONNECTED,
                             checked_at=datetime.now(timezone.utc), version="1.0")

    async def list_models(self) -> list[ModelInfo]:
        return [ModelInfo(name="demo-7b", runtime=self.name, loaded=True)]


dock = ModelDock()
dock.register_adapter(MyRuntime())
```

Rules for a good adapter:

- **Declare only real capabilities.** If your runtime cannot unload, do not include
  `Capability.UNLOAD_MODEL`. The dashboard will not offer the button.
- **Use `limitations`** to explain why something is unavailable; the inspector shows it.
- **Return `None` for fields you cannot measure.** Never fill in a placeholder.
- **Report problems in `health()`** rather than raising, so one broken runtime cannot affect the
  others.
- To support load/unload, add the capabilities and implement `load_model(model)` and
  `unload_model(model)`.

A complete runnable version is in `examples/custom_adapter.py`.
