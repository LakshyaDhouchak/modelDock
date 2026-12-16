"""Shared base for HTTP runtimes. Only loopback endpoints are accepted."""

from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlsplit

import httpx

from modeldock.adapters.base import RuntimeAdapter
from modeldock.core.errors import ConfigurationError, RuntimeOperationError
from modeldock.core.models import ConnectionState, RuntimeHealth


class HttpAdapter(RuntimeAdapter):
    default_endpoint: str

    def __init__(
        self,
        endpoint: str | None = None,
        *,
        token: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.endpoint = self._validate(endpoint or self.default_endpoint)
        self._headers = {"Authorization": f"Bearer {token}"} if token else {}
        self._transport = transport

    async def _request(
        self, method: str, path: str, body: dict[str, Any] | None = None, timeout: float = 5
    ) -> httpx.Response:
        try:
            async with httpx.AsyncClient(
                base_url=self.endpoint,
                headers=self._headers,
                transport=self._transport,
                timeout=timeout,
                trust_env=False,
            ) as client:
                response = await client.request(method, path, json=body)
                response.raise_for_status()
                return response
        except httpx.HTTPError as exc:
            raise RuntimeOperationError(f"{self.name}: {exc}") from exc

    async def _text(self, path: str) -> str:
        return (await self._request("GET", path)).text

    async def _json(self, path: str) -> dict[str, Any]:
        try:
            data = (await self._request("GET", path)).json()
        except ValueError as exc:
            raise RuntimeOperationError(f"{self.name}: invalid JSON from {path}") from exc
        if not isinstance(data, dict):
            raise RuntimeOperationError(f"{self.name}: unexpected response from {path}")
        return data

    def set_endpoint(self, endpoint: str) -> None:
        """Point at another address on this machine."""
        self.endpoint = self._validate(endpoint)

    @staticmethod
    def _validate(endpoint: str) -> str:
        endpoint = endpoint.rstrip("/")
        url = urlsplit(endpoint)
        if url.scheme not in ("http", "https") or url.hostname not in (
            "127.0.0.1",
            "localhost",
            "::1",
        ):
            raise ConfigurationError(f"Endpoint must be on this machine: {endpoint}")
        return endpoint

    async def _version(self) -> str | None:
        """Raise if unreachable; return None when the runtime reports no version."""
        await self.list_models()
        return None

    async def health(self) -> RuntimeHealth:
        now = datetime.now(timezone.utc)
        try:
            version = await self._version()
        except Exception as exc:  # a broken runtime must never break ModelDock
            refused = isinstance(exc.__cause__, httpx.ConnectError)
            state = ConnectionState.DISCONNECTED if refused else ConnectionState.ERROR
            return RuntimeHealth(state=state, checked_at=now, error=str(exc))
        return RuntimeHealth(state=ConnectionState.CONNECTED, checked_at=now, version=version)
