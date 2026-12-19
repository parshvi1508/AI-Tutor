"""Runs voice models in a child process, one model at a time.

Whisper and Kokoro together exceed a 512MB instance, and swapping them inside
one process leaves too much fragmented memory behind. A process per model
hands everything back on a swap or when idle, and if the kernel does run out
of memory it kills this child, not the API: voice must never block learning.
"""

import contextlib
import logging
import multiprocessing
import threading
from collections.abc import Callable
from multiprocessing.connection import Connection
from typing import Any, TypeVar

logger = logging.getLogger(__name__)

IDLE_SECONDS = 60.0

_T = TypeVar("_T")


class VoiceWorkerError(RuntimeError):
    """The model failed, timed out, or its process died."""


def _serve(connection: Connection) -> None:
    with contextlib.suppress(EOFError):
        while True:
            fn, args = connection.recv()
            try:
                connection.send((True, fn(*args)))
            except Exception as exc:
                connection.send((False, f"{type(exc).__name__}: {exc}"))


class VoiceRuntime:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._owner: str | None = None
        self._process: Any = None
        self._connection: Any = None
        self._idle_timer: threading.Timer | None = None

    def call(self, owner: str, fn: Callable[..., _T], args: tuple, timeout: float) -> _T:
        """Runs module-level `fn(*args)` in the process holding `owner`'s model.
        Blocks, and serialises all voice work, so call it off the event loop."""
        with self._lock:
            if self._idle_timer:
                self._idle_timer.cancel()
            if self._owner != owner or self._process is None or not self._process.is_alive():
                self._stop()
                self._start(owner)
            try:
                return self._exchange(fn, args, timeout)
            finally:
                self._idle_timer = threading.Timer(IDLE_SECONDS, self.stop_if_idle)
                self._idle_timer.daemon = True
                self._idle_timer.start()

    def _exchange(self, fn: Callable[..., _T], args: tuple, timeout: float) -> _T:
        try:
            self._connection.send((fn, args))
            if not self._connection.poll(timeout):
                raise TimeoutError(f"no result within {timeout:.0f}s")
            succeeded, result = self._connection.recv()
        except (EOFError, OSError) as exc:  # TimeoutError is an OSError
            self._stop()
            raise VoiceWorkerError(f"Voice worker stopped: {exc or 'process died'}") from exc
        if not succeeded:
            raise VoiceWorkerError(result)
        value: _T = result
        return value

    def _start(self, owner: str) -> None:
        context = multiprocessing.get_context("spawn")
        self._connection, child_end = context.Pipe()
        self._process = context.Process(target=_serve, args=(child_end,), daemon=True)
        self._process.start()
        # Without this the pipe never reports EOF when the child dies.
        child_end.close()
        self._owner = owner

    def _stop(self) -> None:
        if self._connection is not None:
            self._connection.close()
        if self._process is not None:
            self._process.kill()
            self._process.join()
        self._process = self._connection = self._owner = None

    def stop_if_idle(self) -> None:
        # A call in progress holds the lock and schedules its own timer.
        if self._lock.acquire(blocking=False):
            try:
                self._stop()
            finally:
                self._lock.release()


voice_runtime = VoiceRuntime()
