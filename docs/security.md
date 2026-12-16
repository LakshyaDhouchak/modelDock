# Security

## The short version

- ModelDock has **no user accounts and no login**.
- It only listens on **this machine** (`127.0.0.1` / `localhost`).
- It blocks **websites in your browser** from reading private state or making changes.
- It does **not** protect against **other users or programs on the same computer**. Do not run it
  on a shared machine.
- **Remote access is not supported.** Use an SSH tunnel.

## Threat model

| Threat | Protected? | How |
|---|---|---|
| Another computer on your network | Yes | Binds to loopback only. Other `host` values are rejected by configuration. |
| A malicious website you visit, making requests to `127.0.0.1:8765` | Yes | Origin check, per-process token for changes, CORS not enabled |
| DNS rebinding (a site making its domain resolve to `127.0.0.1`) | Yes | `Host` header allow-list (`127.0.0.1`, `localhost`) |
| Clickjacking (embedding the dashboard in a hidden frame) | Yes | `X-Frame-Options: DENY`, CSP `frame-ancestors 'none'` |
| Script injection in the dashboard | Mitigated | CSP `script-src 'self'`; runtime data rendered as text, never HTML |
| Oversized requests | Yes | 64 KiB body limit |
| Another user account on the same machine | **No** | They can reach `127.0.0.1` too |
| Malware running as you | **No** | It can do anything you can |

## Controls in detail

### Network binding

`host` accepts only `"127.0.0.1"` or `"localhost"`. Setting `0.0.0.0` or a LAN address raises
`ConfigurationError`. This is deliberate: without authentication, exposing ModelDock to a network
would let anyone on it load models and read your workload data.

### Host header check

Every request must carry `Host: 127.0.0.1:<port>` or `Host: localhost:<port>`. Anything else gets
`400`. This defeats DNS rebinding, where a website points its own domain at `127.0.0.1` to
bypass the browser's same-origin rules.

### Origin check

If a request carries an `Origin` header (browsers always send it for cross-site requests and
WebSockets), it must be ModelDock's own origin or one you listed in `dev_origins`. Otherwise:
`403 Origin not allowed`. `dev_origins` takes exact origins only. Wildcards and paths are
rejected.

### Change token

Every `POST` and `PUT` requires `X-ModelDock-Token`. The token:

- is 32 random bytes from `secrets.token_urlsafe`, regenerated at each start;
- is compared in constant time;
- is served by `GET /api/session` with `Cache-Control: no-store`.

A website cannot read it, because the origin check blocks the request and the browser's
same-origin policy blocks reading the response.

### Response headers

```text
Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline';
                         img-src 'self' data:; font-src 'self'; connect-src 'self';
                         object-src 'none'; base-uri 'none'; form-action 'self';
                         frame-ancestors 'none'
X-Frame-Options: DENY
X-Content-Type-Options: nosniff
Referrer-Policy: no-referrer
Cache-Control: no-store          (on /api/*)
```

`style-src 'unsafe-inline'` is needed because the charting library positions elements with
inline styles. Scripts are never inline.

### Runtime endpoints and secrets

- Runtime endpoints must be `http://` or `https://` URLs.
- Runtime tokens (such as LM Studio's) are held in memory only: never written to `settings.json`,
  the database or logs.
- `session.log()` and captured content pass through redaction of common secret patterns. Do not
  rely on it as your only safeguard.

### Files

`settings.json` and the database are created with owner-only permissions where the operating
system supports it. A corrupt database is renamed `modeldock.db.corrupt-<time>` and a fresh one
is created. Nothing is deleted.

## Accessing ModelDock from another machine

Use an SSH tunnel. Traffic is encrypted, and only people with SSH access can connect:

```bash
# On your laptop, connecting to the machine running ModelDock:
ssh -L 8765:127.0.0.1:8765 you@gpu-box
# then open http://127.0.0.1:8765 on your laptop
```

Do not put ModelDock behind a reverse proxy that exposes it to a network. The `Host` check will
reject proxied requests, and even if you worked around it, there is no authentication.

## Reporting a vulnerability

Please **do not** open a public issue. Report it privately to the maintainers through the
repository's security advisory feature ("Report a vulnerability"). Include the version, steps to
reproduce, and the impact you expect. We aim to acknowledge reports within 3 working days.
