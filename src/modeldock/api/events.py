"""Event history over HTTP and live events and resource samples over one WebSocket."""

import asyncio
from collections.abc import Callable, Coroutine
from typing import Any

import anyio
from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

from modeldock.core.models import Event
from modeldock.resources.monitor import ResourceMonitor
from modeldock.storage.database import Database

BATCH = 100
MAX_SOCKETS = 16
POLL_SECONDS = 0.5
SEND_TIMEOUT = 10


def event_router(
    database: Callable[[], Database], monitor: ResourceMonitor, origins: set[str]
) -> APIRouter:
    router = APIRouter(prefix="/api")
    sockets: set[WebSocket] = set()

    @router.get("/events")
    def events(
        after: int | None = Query(None, ge=0),
        type: str | None = None,
        limit: int = Query(BATCH, ge=1, le=1000),
    ) -> list[Event]:
        """Newest first; with `after`, oldest first from that id."""
        return database().events(limit, after, type)

    async def send(ws: WebSocket, data: dict[str, object]) -> None:
        await asyncio.wait_for(ws.send_json(data), SEND_TIMEOUT)

    async def push(ws: WebSocket, cursor: int) -> None:
        sampled = None
        while True:
            # Reading from the database also picks up events from other processes.
            batch = await asyncio.to_thread(database().events, BATCH, cursor)
            if batch and batch[0].id > cursor + 1:  # retention removed some
                await send(ws, {"type": "gap", "after": cursor, "next": batch[0].id})
            for event in batch:
                await send(ws, {"type": "event", "data": event.model_dump(mode="json")})
                cursor = event.id
            snapshot = await asyncio.to_thread(monitor.latest)
            if snapshot.timestamp != sampled:
                sampled = snapshot.timestamp
                await send(ws, {"type": "resources", "data": snapshot.model_dump(mode="json")})
            if len(batch) < BATCH:
                await asyncio.sleep(POLL_SECONDS)

    async def until_closed(ws: WebSocket) -> None:
        while (await ws.receive())["type"] != "websocket.disconnect":
            pass  # the stream is one-way; client messages are ignored

    @router.websocket("/ws")
    async def stream(ws: WebSocket, after: int | None = Query(None, ge=0)) -> None:
        origin = ws.headers.get("origin")
        if origin is not None and origin not in origins:
            await ws.close(1008)
            return
        if len(sockets) >= MAX_SOCKETS:
            await ws.close(1013)
            return
        sockets.add(ws)
        try:
            await ws.accept()
            latest = await asyncio.to_thread(database().last_event_id)
            cursor = latest if after is None else min(after, latest)
            async with anyio.create_task_group() as group:

                async def run(part: Coroutine[Any, Any, None]) -> None:
                    # Whichever side ends first (disconnect, slow client) stops the other.
                    try:
                        await part
                    except (WebSocketDisconnect, TimeoutError, asyncio.TimeoutError):
                        pass
                    group.cancel_scope.cancel()

                await send(ws, {"type": "hello", "cursor": cursor})
                group.start_soon(run, push(ws, cursor))
                group.start_soon(run, until_closed(ws))
        except (WebSocketDisconnect, TimeoutError, asyncio.TimeoutError):
            pass
        finally:
            sockets.discard(ws)

    return router
