"""Per-process token that state-changing routes require."""

import secrets
from collections.abc import Callable
from typing import Annotated

from fastapi import Header, HTTPException


def create_token() -> tuple[str, Callable[..., None]]:
    token = secrets.token_urlsafe(32)

    def authorize(x_modeldock_token: Annotated[str, Header()] = "") -> None:
        if not secrets.compare_digest(x_modeldock_token.encode(), token.encode()):
            raise HTTPException(403, "Missing or invalid token")

    return token, authorize
