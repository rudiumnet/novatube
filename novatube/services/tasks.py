"""Background execution with results delivered on the Qt main thread.

Network calls and disk I/O never run on the UI thread. ``TaskRunner.submit`` executes a
callable in a thread pool and invokes ``on_done``/``on_error`` back on the main thread,
skipping the callback when its owner widget has been destroyed meanwhile.
"""
from __future__ import annotations

import logging
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any, Callable

import shiboken6
from PySide6.QtCore import QObject, Qt, Signal

log = logging.getLogger(__name__)


class TaskRunner(QObject):
    _finished = Signal(object)

    def __init__(self, max_workers: int = 8, parent: QObject | None = None):
        super().__init__(parent)
        self._pool = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="nova")
        self._finished.connect(self._dispatch, Qt.ConnectionType.QueuedConnection)
        self._closed = False

    def submit(
        self,
        fn: Callable[..., Any],
        *args: Any,
        on_done: Callable[[Any], None] | None = None,
        on_error: Callable[[BaseException], None] | None = None,
        owner: QObject | None = None,
        **kwargs: Any,
    ) -> Future:
        if self._closed:
            fut: Future = Future()
            fut.cancel()
            return fut
        fut = self._pool.submit(fn, *args, **kwargs)
        if on_done is not None or on_error is not None:
            fut.add_done_callback(lambda f: self._post(f, on_done, on_error, owner))
        else:
            fut.add_done_callback(_log_failure)
        return fut

    def _post(self, fut: Future, on_done, on_error, owner) -> None:
        if self._closed:
            return
        try:
            self._finished.emit((fut, on_done, on_error, owner))
        except RuntimeError:  # runner already deleted during shutdown
            pass

    def _dispatch(self, payload) -> None:
        fut, on_done, on_error, owner = payload
        if owner is not None and not shiboken6.isValid(owner):
            return
        if fut.cancelled():
            return
        exc = fut.exception()
        try:
            if exc is None:
                if on_done is not None:
                    on_done(fut.result())
            elif on_error is not None:
                on_error(exc)
            else:
                log.warning("Background task failed: %s", exc)
        except Exception:
            log.exception("Error in task callback")

    def shutdown(self) -> None:
        self._closed = True
        self._pool.shutdown(wait=False, cancel_futures=True)


def _log_failure(fut: Future) -> None:
    if not fut.cancelled() and fut.exception() is not None:
        log.warning("Background task failed: %s", fut.exception())
