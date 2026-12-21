"""In-app notifications: new uploads from subscribed/followed channels plus app messages.

The YouTube Data API has no notifications endpoint, so NovaTube checks each channel's public
RSS feed on a timer (no quota cost) and records anything published since the last check.
"""
from __future__ import annotations

import logging
import time

from PySide6.QtCore import QObject, QTimer, Signal

from novatube.app.settings import Settings
from novatube.database.models import Notification
from novatube.database.repository import Repositories
from novatube.services.tasks import TaskRunner
from novatube.services.youtube import parsing

log = logging.getLogger(__name__)


class NotificationCenter(QObject):
    changed = Signal()
    arrived = Signal(list)   # list[Notification] newly added (for toasts / tray)

    def __init__(self, repos: Repositories, settings: Settings, tasks: TaskRunner, youtube, recommendations,
                 parent: QObject | None = None):
        super().__init__(parent)
        self.repos = repos
        self.settings = settings
        self.tasks = tasks
        self.youtube = youtube
        self.recommendations = recommendations
        self._busy = False
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.check_uploads)
        settings.changed.connect(self._on_setting)
        self._apply_interval()

    def start(self, initial_delay_ms: int = 8000) -> None:
        if self.settings.get("notifications.new_uploads", True):
            QTimer.singleShot(initial_delay_ms, self.check_uploads)

    def _apply_interval(self) -> None:
        minutes = max(10, int(self.settings.get("notifications.interval_min", 30) or 30))
        self._timer.start(minutes * 60_000)

    def _on_setting(self, key: str, _value) -> None:
        if key == "notifications.interval_min":
            self._apply_interval()

    # ------------------------------------------------------------------ queries
    def list(self, limit: int = 60) -> list[Notification]:
        return self.repos.notifications.list(limit)

    def unread_count(self) -> int:
        return self.repos.notifications.unread_count()

    def mark_all_read(self) -> None:
        self.repos.notifications.mark_all_read()
        self.changed.emit()

    def mark_read(self, notification_id: int) -> None:
        self.repos.notifications.mark_read(notification_id)
        self.changed.emit()

    def clear(self) -> None:
        self.repos.notifications.clear()
        self.changed.emit()

    def add_app_message(self, title: str, body: str = "") -> None:
        self.repos.notifications.add("app", title, body, video_id=f"app-{time.time_ns()}")
        self.changed.emit()

    # ------------------------------------------------------------------ upload checks
    def check_uploads(self) -> None:
        if self._busy or not self.settings.get("notifications.new_uploads", True):
            return
        self._busy = True
        self.tasks.submit(self._check_worker, on_done=self._checked, on_error=self._failed, owner=self)

    def _failed(self, exc: BaseException) -> None:
        self._busy = False
        log.info("Upload check failed: %s", exc)

    def _checked(self, added: list[Notification]) -> None:
        self._busy = False
        if added:
            self.changed.emit()
            self.arrived.emit(added)

    def _check_worker(self) -> list[Notification]:
        channels = self.recommendations.subscription_channels()[:60]
        if not channels:
            return []
        videos = self.youtube.feeds([cid for cid, _t, _a in channels], per_channel=15)
        by_channel: dict[str, list] = {}
        for video in videos:
            by_channel.setdefault(video.channel_id, []).append(video)
        now = time.time()
        added_ids: list[str] = []
        for channel_id, items in by_channel.items():
            newest = max((parsing.timestamp(v.published_at) for v in items), default=0.0)
            last_seen = self.repos.feed_seen.get(channel_id)
            if last_seen is not None:
                for video in items:
                    ts = parsing.timestamp(video.published_at)
                    if ts > last_seen and ts > now - 3 * 86400:
                        title = f"{video.channel_title or 'A channel you follow'} uploaded"
                        if self.repos.notifications.add("upload", title, video.title, video.id, video.channel_id,
                                                        video.thumbnail(320), created_at=ts):
                            added_ids.append(video.id)
            if newest:
                self.repos.feed_seen.set(channel_id, newest)
        self.repos.notifications.trim(200)
        if not added_ids:
            return []
        return [n for n in self.repos.notifications.list(100) if n.video_id in set(added_ids)]
