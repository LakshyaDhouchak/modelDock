# Contributing

    python -m venv .venv && . .venv/bin/activate
    pip install -e ".[dev]" && playwright install chromium
    cd frontend && npm ci && npm run build && cd ..

Live dashboard development (hot reload against a real backend):

    python -m modeldock --no-open --dev-origin http://localhost:5173   # terminal 1
    cd frontend && npm run dev                                          # terminal 2, open :5173

`--dev-origin` trusts one exact origin (no wildcards). For a remote dev host, also set
`MODELDOCK_DEV_HOSTS=<hostname>` for Vite and pass that host's origin to `--dev-origin`.

Before opening a pull request:

    ruff check . && ruff format --check . && mypy && pytest     # backend + Playwright e2e
    cd frontend && npx tsc --noEmit && npx vitest run            # frontend

Rules that keep the product honest:

- Never invent a measurement. Return `None` / show "Unavailable" with a reason.
- A runtime adapter declares only capabilities it truly has, and lists `limitations`.
- Only managed workloads may be controlled; external/unknown ones are observe-only.
- No telemetry, no outbound calls except configured local runtimes, nothing captured by default.
- State-changing endpoints must use the `authorize` dependency.
- Update the docs and `CHANGELOG.md` with the change.

New runtime: subclass `RuntimeAdapter` in `src/modeldock/adapters/runtimes/`, add tests with mocked
HTTP, register it in discovery. New GPU vendor: implement `GpuProvider`.