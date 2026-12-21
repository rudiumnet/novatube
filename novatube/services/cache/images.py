"""Asynchronous image loading with an in-memory LRU and an on-disk cache."""
from __future__ import annotations

import hashlib
import logging
import os
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable

import shiboken6
from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QImage, QPixmap

from novatube.services.http import HttpClient, NetworkError

log = logging.getLogger(__name__)

Callback = Callable[[QPixmap], None]


class ImageLoader(QObject):
    _ready = Signal(str, object)   # key, QImage | None

    def __init__(self, http: HttpClient, cache_dir: Path, memory_items: int = 500, max_disk_mb: int = 400,
                 parent: QObject | None = None):
        super().__init__(parent)
        self.http = http
        self.cache_dir = cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.max_disk_bytes = max_disk_mb * 1024 * 1024
        self._memory: OrderedDict[str, QPixmap] = OrderedDict()
        self._memory_items = memory_items
        self._pending: dict[str, list[tuple[Callback, QObject | None, Callable[[], None] | None]]] = {}
        self._failed: dict[str, float] = {}
        self._pool = ThreadPoolExecutor(max_workers=6, thread_name_prefix="nova-img")
        self._ready.connect(self._deliver, Qt.ConnectionType.QueuedConnection)
        self.offline = False

    # ------------------------------------------------------------------ API
    def cached(self, url: str, max_side: int = 0) -> QPixmap | None:
        key = self._key(url, max_side)
        pixmap = self._memory.get(key)
        if pixmap is not None:
            self._memory.move_to_end(key)
        return pixmap

    def load(self, url: str, callback: Callback, owner: QObject | None = None, max_side: int = 0,
             on_error: Callable[[], None] | None = None) -> None:
        """Deliver ``url`` as a QPixmap to ``callback`` on the UI thread (immediately if cached)."""
        if not url:
            if on_error is not None:
                on_error()
            return
        key = self._key(url, max_side)
        pixmap = self.cached(url, max_side)
        if pixmap is not None:
            callback(pixmap)
            return
        failed_at = self._failed.get(key)
        if failed_at and time.time() - failed_at < 600:
            if on_error is not None:
                on_error()
            return
        waiters = self._pending.get(key)
        if waiters is not None:
            waiters.append((callback, owner, on_error))
            return
        self._pending[key] = [(callback, owner, on_error)]
        self._pool.submit(self._work, key, url, max_side)

    def disk_usage(self) -> int:
        total = 0
        for entry in os.scandir(self.cache_dir):
            if entry.is_file():
                total += entry.stat().st_size
        return total

    def clear_disk(self) -> None:
        for entry in os.scandir(self.cache_dir):
            if entry.is_file():
                try:
                    os.remove(entry.path)
                except OSError:
                    pass
        self._memory.clear()
        self._failed.clear()

    def trim_disk(self) -> None:
        """Keep the disk cache under its size budget (oldest files go first)."""
        try:
            files = [(e.stat().st_mtime, e.stat().st_size, e.path) for e in os.scandir(self.cache_dir) if e.is_file()]
        except OSError:
            return
        total = sum(f[1] for f in files)
        if total <= self.max_disk_bytes:
            return
        for _mtime, size, path in sorted(files):
            try:
                os.remove(path)
            except OSError:
                continue
            total -= size
            if total <= self.max_disk_bytes * 0.8:
                break

    def shutdown(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)

    # ------------------------------------------------------------------ internals
    @staticmethod
    def _key(url: str, max_side: int) -> str:
        return f"{max_side}|{url}"

    def _path(self, url: str) -> Path:
        return self.cache_dir / (hashlib.sha1(url.encode("utf-8")).hexdigest() + ".img")

    def _work(self, key: str, url: str, max_side: int) -> None:
        image: QImage | None = None
        try:
            path = self._path(url)
            data: bytes | None = None
            if path.exists():
                try:
                    data = path.read_bytes()
                    os.utime(path, None)
                except OSError:
                    data = None
            if data is None:
                data = self.http.get_bytes(url)
                self.offline = False
                tmp = path.with_suffix(".tmp")
                try:
                    tmp.write_bytes(data)
                    os.replace(tmp, path)
                except OSError:
                    pass
            img = QImage()
            if img.loadFromData(data) and not img.isNull():
                if max_side and max(img.width(), img.height()) > max_side:
                    img = img.scaled(max_side, max_side, Qt.AspectRatioMode.KeepAspectRatio,
                                     Qt.TransformationMode.SmoothTransformation)
                image = img
        except NetworkError as exc:
            self.offline = self.http.offline_hint
            log.debug("Image load failed %s: %s", url, exc)
        except Exception:
            log.exception("Image decode failed for %s", url)
        try:
            self._ready.emit(key, image)
        except RuntimeError:
            pass

    def _deliver(self, key: str, image: QImage | None) -> None:
        waiters = self._pending.pop(key, [])
        if image is None:
            self._failed[key] = time.time()
            for _callback, owner, on_error in waiters:
                if on_error is not None and (owner is None or shiboken6.isValid(owner)):
                    try:
                        on_error()
                    except Exception:
                        log.exception("Image error callback failed")
            return
        pixmap = QPixmap.fromImage(image)
        self._memory[key] = pixmap
        while len(self._memory) > self._memory_items:
            self._memory.popitem(last=False)
        for callback, owner, _on_error in waiters:
            if owner is not None and not shiboken6.isValid(owner):
                continue
            try:
                callback(pixmap)
            except RuntimeError:
                pass
            except Exception:
                log.exception("Image callback failed")
