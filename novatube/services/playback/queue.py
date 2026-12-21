"""The play queue (persisted locally)."""
from __future__ import annotations

import random

from PySide6.QtCore import QObject, Signal

from novatube.database.repository import QueueRepository
from novatube.services.youtube.models import Video


class PlaybackQueue(QObject):
    changed = Signal()

    def __init__(self, repo: QueueRepository | None, parent: QObject | None = None):
        super().__init__(parent)
        self._repo = repo
        self._items: list[Video] = [Video.from_dict(d) for d in repo.load()] if repo else []
        self._index = -1

    # ------------------------------------------------------------------ queries
    @property
    def items(self) -> list[Video]:
        return list(self._items)

    @property
    def index(self) -> int:
        return self._index

    def __len__(self) -> int:
        return len(self._items)

    def position_of(self, video_id: str) -> int:
        for i, video in enumerate(self._items):
            if video.id == video_id:
                return i
        return -1

    def upcoming(self) -> list[Video]:
        return self._items[self._index + 1:] if self._index >= 0 else list(self._items)

    def peek_next(self) -> Video | None:
        nxt = self._index + 1
        return self._items[nxt] if 0 <= nxt < len(self._items) else None

    def peek_previous(self) -> Video | None:
        prev = self._index - 1
        return self._items[prev] if self._index > 0 and prev < len(self._items) else None

    # ------------------------------------------------------------------ mutations
    def set_current(self, video_id: str) -> None:
        """Called whenever a video starts playing; marks it current if it's queued."""
        self._index = self.position_of(video_id)
        self.changed.emit()

    def advance(self) -> Video | None:
        video = self.peek_next()
        if video is not None:
            self._index += 1
            self.changed.emit()
        return video

    def back(self) -> Video | None:
        video = self.peek_previous()
        if video is not None:
            self._index -= 1
            self.changed.emit()
        return video

    def add(self, video: Video) -> bool:
        if self.position_of(video.id) >= 0:
            return False
        self._items.append(video)
        self._commit()
        return True

    def add_many(self, videos: list[Video]) -> int:
        added = 0
        for video in videos:
            if self.position_of(video.id) < 0:
                self._items.append(video)
                added += 1
        if added:
            self._commit()
        return added

    def play_next(self, video: Video) -> None:
        existing = self.position_of(video.id)
        if existing >= 0:
            if existing == self._index:
                return
            self._items.pop(existing)
            if existing < self._index:
                self._index -= 1
        self._items.insert(self._index + 1, video)
        self._commit()

    def replace(self, videos: list[Video], start: int = 0) -> Video | None:
        unique: dict[str, Video] = {}
        for video in videos:
            unique.setdefault(video.id, video)
        self._items = list(unique.values())
        self._index = min(max(start, 0), len(self._items) - 1) if self._items else -1
        self._commit()
        return self._items[self._index] if self._index >= 0 else None

    def shuffle_upcoming(self) -> None:
        head = self._items[: self._index + 1]
        tail = self._items[self._index + 1:]
        random.shuffle(tail)
        self._items = head + tail
        self._commit()

    def remove(self, video_id: str) -> None:
        pos = self.position_of(video_id)
        if pos < 0:
            return
        self._items.pop(pos)
        if pos < self._index:
            self._index -= 1
        elif pos == self._index:
            self._index = -1
        self._commit()

    def move(self, video_id: str, new_index: int) -> None:
        pos = self.position_of(video_id)
        if pos < 0:
            return
        current = self._items[self._index] if self._index >= 0 else None
        video = self._items.pop(pos)
        new_index = max(0, min(new_index, len(self._items)))
        self._items.insert(new_index, video)
        if current is not None:
            self._index = self.position_of(current.id)
        self._commit()

    def clear(self) -> None:
        self._items = []
        self._index = -1
        self._commit()

    def clear_played(self) -> None:
        if self._index > 0:
            self._items = self._items[self._index:]
            self._index = 0
            self._commit()

    def _commit(self) -> None:
        if self._repo is not None:
            self._repo.save([v.to_dict() for v in self._items])
        self.changed.emit()
