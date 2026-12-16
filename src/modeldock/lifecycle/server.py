"""Local server lifecycle: bind, run, stop."""

import os
import socket
import threading
import time

import uvicorn
from fastapi import FastAPI

from modeldock.core.errors import StartupError
from modeldock.core.models import LifecycleState


class ServerLifecycle:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._server: uvicorn.Server | None = None
        self._thread: threading.Thread | None = None

    @property
    def state(self) -> LifecycleState:
        server = self._server
        if server is None:
            return LifecycleState.STOPPED
        if server.should_exit:
            return LifecycleState.STOPPING
        return LifecycleState.RUNNING if server.started else LifecycleState.STARTING

    def start(self, app: FastAPI, host: str, port: int, block: bool) -> None:
        with self._lock:
            if self._server is not None:
                raise StartupError("ModelDock is already running")
            sock = self._bind(host, port)
            server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
            self._server = server

        def serve() -> None:
            try:
                server.run(sockets=[sock])
            finally:
                sock.close()
                self._server = None

        if block:
            try:
                serve()
            except KeyboardInterrupt:
                pass
            return
        self._thread = threading.Thread(target=serve, name="modeldock-server", daemon=True)
        self._thread.start()
        deadline = time.monotonic() + 10
        while not server.started:
            if not self._thread.is_alive() or time.monotonic() > deadline:
                server.should_exit = True
                raise StartupError("Server did not start")
            time.sleep(0.02)

    def stop(self) -> None:
        if self._server is not None:
            self._server.should_exit = True
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=10)

    @staticmethod
    def _bind(host: str, port: int) -> socket.socket:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        # On Windows SO_REUSEADDR would allow two servers on one port.
        if os.name != "nt":
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((host, port))
            sock.listen()
        except OSError as exc:
            sock.close()
            raise StartupError(f"Cannot listen on {host}:{port}: {exc}") from exc
        return sock
