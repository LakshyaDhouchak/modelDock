# HTTP and WebSocket API reference

The dashboard is built entirely on this API, so anything the dashboard does, your scripts can do.
For Python code, the [SDK](sdk.md) is simpler. Use the API from other languages or tools.

**Base URL:** `http://127.0.0.1:8765` (or your configured port). All bodies are JSON.

FastAPI's interactive docs are served at `/docs`, and the OpenAPI schema at `/openapi.json`.

## Authentication

There are no accounts. Two rules apply:

| Request | Requirement |
|---|---|
| Reads (`GET`) and the WebSocket | None, from this machine |
| Changes (`POST`, `PUT`) | Header `X-ModelDock-Token: <token>` |

Get the token from `GET /api/session`. It is random, regenerated every time ModelDock starts,
and held only in memory.

```bash
TOKEN=$(curl -s http://127.0.0.1:8765/api/session | python -c "import sys,json;print(json.load(sys.stdin)['token'])")

curl -X POST http://127.0.0.1:8765/api/models/load \
  -H "Content-Type: application/json" \
  -H "X-ModelDock-Token: $TOKEN" \
  -d '{"runtime": "ollama", "model": "llama3:8b"}'
```

The token stops **websites** in your browser from making changes (cross-site request forgery).
It does not stop other programs on this machine, which can read it. See [Security](security.md).

Every request is also checked for:

- **Host**: must be `127.0.0.1` or `localhost`, otherwise `400`.
- **Origin**: if present, must be ModelDock's own (or a configured `dev_origins`), otherwise `403`.
- **Body size**: at most 64 KiB, otherwise `413`.

## Errors

Errors return a JSON body with a `detail` field:

```json
{ "detail": "ollama cannot unload models" }
```

| Status | Meaning |
|---|---|
| `400` | Host header not allowed |
| `403` | Origin not allowed, or missing / invalid token |
| `404` | Unknown runtime, model or workload |
| `409` | Action not possible in this state, e.g. cancelling an external workload |
| `413` | Request body too large |
| `422` | Validation failed; `detail` lists each field |
| `502` | The runtime returned an error |
| `503` | Storage unavailable (data directory not writable) |

## Endpoints

### System

| Method | Path | Description |
|---|---|---|
| GET | `/api/health` | `{"status": "ok", "version": "1.0.0", "runtimes": [...]}`. Use for liveness checks. |
| GET | `/api/session` | `{"token": "..."}` |
| GET | `/api/overview` | Everything the Overview tab needs: status (`starting`, `healthy`, `attention`, `critical`) with reasons, environment, telemetry freshness, counts |
| GET | `/api/settings` | Current settings, version, data directory, stored-sample counts |
| PUT | `/api/settings` | Change live settings. **Token.** Body: any of `monitoring_interval`, `history_retention_days`, `event_retention`, `persist_interval`, `process_limit`, `capture_content`, `environment_name`. Unknown fields → `422`. |
| POST | `/api/data/purge` | Delete stored data. **Token.** Body: `{"scope": "history" \| "events" \| "content" \| "logs" \| "workloads"}`. Returns `{"removed": <rows>}`. |

### Resources

| Method | Path | Description |
|---|---|---|
| GET | `/api/resources` | Latest snapshot |
| GET | `/api/resources/history` | In-memory snapshots, oldest first |
| GET | `/api/resources/trends?range=1h` | Stored history. `range`: `1h`, `6h`, `24h`, `7d`, `30d`. Up to 240 points. |

### Runtimes

| Method | Path | Description |
|---|---|---|
| GET | `/api/runtimes` | All runtimes with health, capabilities, model count, latency, activity |
| GET | `/api/runtimes/{name}/inspect` | Version, endpoint, capabilities and limitations |
| POST | `/api/runtimes/{name}/test` | Probe now. **Token.** |
| POST | `/api/runtimes/{name}/connect` | Resume polling. **Token.** |
| POST | `/api/runtimes/{name}/disconnect` | Stop polling. **Token.** |
| POST | `/api/runtimes/{name}/reconnect` | Clear state and probe. **Token.** |
| PUT | `/api/runtimes/{name}/endpoint` | Body `{"endpoint": "http://127.0.0.1:11500"}`. **Token.** |

`llama.cpp` contains a dot; it is a valid path segment (`/api/runtimes/llama.cpp/inspect`).

### Models

| Method | Path | Description |
|---|---|---|
| GET | `/api/models?runtime=&loaded=&q=` | `{"models": [...], "errors": {...}}` |
| GET | `/api/models/details?runtime=&model=` | Runtime metadata |
| GET | `/api/models/workloads?runtime=&model=` | Managed workloads that used it |
| POST | `/api/models/load` | Body `{"runtime", "model"}`. **Token.** |
| POST | `/api/models/unload` | Body `{"runtime", "model"}`. **Token.** |

### Workloads

| Method | Path | Description |
|---|---|---|
| GET | `/api/workloads` | Managed, external and unknown workloads |
| GET | `/api/workloads/{id}` | One workload with logs and usage samples |
| POST | `/api/workloads/{id}/cancel` | **Token.** `409` for external or unknown. |

Workloads are created from Python, not over HTTP, because admission must block the code that does
the work.

### Protection

| Method | Path | Description |
|---|---|---|
| GET | `/api/protection` | Pressure, limits, queue, warnings |
| GET | `/api/protection/check?ram_estimate=&vram_estimate=` | Admission decision, estimates in bytes |
| PUT | `/api/protection/policy` | Replace the whole policy. **Token.** Saved to `settings.json`. |

### Analytics and events

| Method | Path | Description |
|---|---|---|
| GET | `/api/analytics?range=24h&model=&runtime=&status=` | See [Analytics](analytics.md). `range`: `1h`, `6h`, `24h`, `7d`, `30d`, `all`. |
| GET | `/api/events?after=&type=&limit=100` | Newest first. With `after=<id>`, oldest first from that ID. `limit` 1–1000. |

## WebSocket

```text
ws://127.0.0.1:8765/api/ws?after=<last event id>
```

Pushes events and live resource samples, so you do not need to poll. The `Origin` check applies;
no token is needed.

Messages are JSON objects with a `type`:

| `type` | Payload | When |
|---|---|---|
| `hello` | `{"cursor": <event id>}` | On connect: the position you are starting from |
| `event` | `{"data": <Event>}` | Each new event, in order |
| `resources` | `{"data": <ResourceSnapshot>}` | Each new resource sample |
| `gap` | `{"after": <id>, "next": <id>}` | Events you had not read were deleted by retention |

**Reconnecting without missing events:** remember the `id` of the last `event` you received and
reconnect with `?after=<id>`. Without `after`, you get only new events from now on.

At most **16** WebSocket connections are accepted at once; extra connections are refused.

```python
import asyncio, json, websockets


async def main():
    async with websockets.connect("ws://127.0.0.1:8765/api/ws") as ws:
        async for raw in ws:
            msg = json.loads(raw)
            if msg["type"] == "event":
                print(msg["data"]["type"], msg["data"]["message"])


asyncio.run(main())
```

(`websockets` is a third-party package: `pip install websockets`.)

## Stability

Endpoints and fields documented here are stable for 1.x. New fields may be added to responses, so
ignore fields you do not recognise. Undocumented endpoints may change.
