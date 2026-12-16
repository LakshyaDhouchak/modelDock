# Model management

ModelDock builds one inventory from every connected runtime. It never downloads, deletes or
converts models; it shows what your runtimes have and asks them to load or unload.

## Listing models

```python
inv = dock.inventory()                       # everything
inv = dock.inventory(runtime="ollama")       # one runtime
inv = dock.inventory(loaded=True)            # only loaded models
inv = dock.inventory(search="llama")         # name contains "llama"

for m in inv.models:
    print(m.runtime, m.name, m.loaded, m.size_bytes)

print(inv.errors)    # {"vllm": "Connection refused"} if a runtime failed to answer
```

One runtime failing never hides the others' models.

## Inventory fields

| Field | Meaning | `None` when |
|---|---|---|
| `name` | Model name as the runtime reports it | Never |
| `runtime` | `ollama`, `llama.cpp`, `lmstudio`, `vllm`, `transformers`, or a custom name | Never |
| `loaded` | Whether it is in memory now | The runtime cannot tell |
| `size_bytes` | Size on disk | Not reported |
| `memory_bytes` / `vram_bytes` | Memory used while loaded | Not loaded, or not reported |
| `parameter_size` | e.g. `"8B"` | Not reported |
| `quantization` | e.g. `"Q4_K_M"` | Not reported |
| `family`, `format`, `context_length` | Model details | Not reported |
| `active_workloads` | Running **managed** workloads naming this runtime and model | (0 if none) |
| `last_seen_loaded` | When **this ModelDock process** last saw it loaded | Never seen loaded |
| `last_used_at` | When the last **managed** workload using it finished | No managed workload used it |

Note that `last_used_at` does not include use by other programs; ModelDock cannot see those
reliably, so it does not guess.

## Inspecting a model

```python
details = dock.inspect_model("ollama", "llama3:8b")
```

Returns the runtime's own metadata. Today only Ollama provides extra details (template, license,
parameters). Other runtimes return the inventory fields.

```python
dock.model_workloads("ollama", "llama3:8b")    # managed workloads that used it
```

## Loading and unloading

```python
dock.load_model("ollama", "llama3:8b")
dock.unload_model("ollama", "llama3:8b")
```

| Runtime | Load | Unload |
|---|---|---|
| Ollama | Yes | Yes |
| LM Studio 0.4.0+ | Yes | Yes |
| llama.cpp | Router mode only | Router mode only |
| vLLM | No (fixed at server start) | No |
| Transformers | No (your code owns the object) | No |

If the runtime does not support the action, the call raises `RuntimeOperationError` with the
reason, and the dashboard does not show the button. An unknown model raises `ModelNotFoundError`.

Things to know before unloading:

- **Another program may be using the model.** ModelDock cannot see every client of a runtime. The
  dashboard asks for confirmation for this reason.
- Loading takes memory immediately. Check `dock.check_admission(vram_estimate=...)` first if you
  are close to your budget. Loads are not subject to admission control, because ModelDock does
  not manage the runtime's memory.
- Every load and unload is recorded as an event.

## HTTP

| Method and path | Purpose |
|---|---|
| `GET /api/models?runtime=&loaded=&q=` | Inventory (`{models, errors}`) |
| `GET /api/models/details?runtime=&model=` | Inspect |
| `GET /api/models/workloads?runtime=&model=` | Managed workloads that used it |
| `POST /api/models/load` body `{"runtime": "...", "model": "..."}` | Load (token required) |
| `POST /api/models/unload` body `{"runtime": "...", "model": "..."}` | Unload (token required) |

See the [API reference](api.md) for authentication.
