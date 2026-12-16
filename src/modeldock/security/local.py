"""Host and Origin checks for HTTP. WebSocket routes must check Origin too."""

from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from modeldock.core.config import Settings

MAX_BODY = 64 * 1024  # every request body is a small JSON document
HEADERS = {
    # Scripts and connections stay same-origin only. Styles allow inline attributes because
    # the charting library positions elements that way.
    "Content-Security-Policy": "default-src 'self'; script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; "
    "connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; "
    "frame-ancestors 'none'",
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


def allowed_origins(settings: Settings) -> set[str]:
    own = {f"http://{h}:{settings.port}" for h in ("127.0.0.1", "localhost")}
    return own | set(settings.dev_origins)


def secure(app: FastAPI, settings: Settings) -> None:
    hosts = ["127.0.0.1", "localhost"]
    origins = allowed_origins(settings)

    @app.middleware("http")
    async def check_origin(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        origin = request.headers.get("origin")
        declared = request.headers.get("content-length", "0")
        if origin is not None and origin not in origins:
            response: Response = JSONResponse({"detail": "Origin not allowed"}, status_code=403)
        elif not declared.isdigit() or int(declared) > MAX_BODY:
            response = JSONResponse({"detail": "Request body too large"}, status_code=413)
        else:
            response = await call_next(request)
        response.headers.update(HEADERS)
        if request.url.path.startswith("/api"):
            response.headers["Cache-Control"] = "no-store"  # includes the token
        return response

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts)
