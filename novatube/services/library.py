"""NovaTube's local library: history, Watch Later, local playlists, follows, hidden items.

Everything here is stored on this computer only (SQLite) and never sent to YouTube.
"""
from __future__ import annotations

import json
import logging
import time
from typing import Any

from PySide6.QtCore import QObject, Signal

from novatube.app.settings import Settings
from novatube.database.models import Follow, HistoryEntry, LocalPlaylist
from novatube.database.repository import Repositories
from novatube.services.youtube.models import Channel, Video

log = logging.getLogger(__name__)

EXPORT_VERSION = 1


class LibraryService(QObject):
    history_changed = Signal()
    playlists_changed = Signal(int)   # playlist id, -1 = list of playlists changed
    follows_changed = Signal()
    hidden_changed = Signal()
    search_history_changed = Signal()

    def __init__(self, repos: Repositories, settings: Settings, parent: QObject | None = None):
        super().__init__(parent)
        self.repos = repos
        self.settings = settings
        self.watch_later_id = repos.playlists.watch_later_id()

    # ------------------------------------------------------------------ history
    def record_view(self, video: Video) -> None:
        if self.settings.get("history.paused"):
            return
        data = video.to_dict()
        data["source"] = ""
        self.repos.history.record_view(data, video.thumbnail(320))
        self.history_changed.emit()

    def save_progress(self, video_id: str, position: float, duration: float | None) -> None:
        if self.settings.get("history.paused") or not video_id:
            return
        completed = bool(duration) and position >= float(duration) * 0.92
        self.repos.history.update_progress(video_id, position, duration, completed)

    def resume_position(self, video_id: str) -> float:
        entry = self.repos.history.get(video_id)
        if not entry or entry.completed or not entry.duration:
            return 0.0
        if entry.position < 15 or entry.position > entry.duration * 0.92:
            return 0.0
        return float(entry.position)

    def history(self, limit: int = 200, offset: int = 0, search: str = "") -> list[HistoryEntry]:
        return self.repos.history.list(limit, offset, search)

    def continue_watching(self, limit: int = 12) -> list[HistoryEntry]:
        return self.repos.history.continue_watching(limit)

    def progress_map(self, video_ids: list[str]) -> dict[str, float]:
        result = {}
        for vid, (position, duration, completed) in self.repos.history.positions(video_ids).items():
            if completed:
                result[vid] = 1.0
            elif duration:
                result[vid] = max(0.0, min(1.0, position / float(duration)))
        return result

    def remove_history(self, video_id: str) -> None:
        self.repos.history.remove(video_id)
        self.history_changed.emit()

    def clear_history(self) -> None:
        self.repos.history.clear()
        self.history_changed.emit()

    # ------------------------------------------------------------------ playlists
    def playlists(self, include_watch_later: bool = True) -> list[LocalPlaylist]:
        return self.repos.playlists.list_playlists(include_watch_later)

    def playlist(self, playlist_id: int) -> LocalPlaylist | None:
        return self.repos.playlists.get(playlist_id)

    def playlist_videos(self, playlist_id: int) -> list[Video]:
        return [Video.from_dict(e.data or {"id": e.video_id}) for e in self.repos.playlists.items(playlist_id)]

    def create_playlist(self, name: str, description: str = "") -> int:
        pid = self.repos.playlists.create(name, description)
        self.playlists_changed.emit(-1)
        return pid

    def rename_playlist(self, playlist_id: int, name: str, description: str | None = None) -> None:
        self.repos.playlists.rename(playlist_id, name, description)
        self.playlists_changed.emit(playlist_id)
        self.playlists_changed.emit(-1)

    def delete_playlist(self, playlist_id: int) -> None:
        self.repos.playlists.delete(playlist_id)
        self.playlists_changed.emit(-1)

    def add_to_playlist(self, playlist_id: int, video: Video) -> bool:
        data = video.to_dict()
        data["source"] = ""
        added = self.repos.playlists.add_item(playlist_id, data)
        if added:
            self.playlists_changed.emit(playlist_id)
            self.playlists_changed.emit(-1)
        return added

    def remove_from_playlist(self, playlist_id: int, video_id: str) -> None:
        self.repos.playlists.remove_item(playlist_id, video_id)
        self.playlists_changed.emit(playlist_id)
        self.playlists_changed.emit(-1)

    def move_in_playlist(self, playlist_id: int, video_id: str, new_index: int) -> None:
        self.repos.playlists.move_item(playlist_id, video_id, new_index)
        self.playlists_changed.emit(playlist_id)

    def clear_playlist(self, playlist_id: int) -> None:
        self.repos.playlists.clear(playlist_id)
        self.playlists_changed.emit(playlist_id)
        self.playlists_changed.emit(-1)

    def playlists_containing(self, video_id: str) -> set[int]:
        return self.repos.playlists.playlists_containing(video_id)

    def in_watch_later(self, video_id: str) -> bool:
        return self.watch_later_id in self.playlists_containing(video_id)

    def toggle_watch_later(self, video: Video) -> bool:
        """Returns True when the video was added, False when it was removed."""
        if self.in_watch_later(video.id):
            self.remove_from_playlist(self.watch_later_id, video.id)
            return False
        self.add_to_playlist(self.watch_later_id, video)
        return True

    # ------------------------------------------------------------------ follows
    def follows(self) -> list[Follow]:
        return self.repos.follows.list()

    def followed_ids(self) -> set[str]:
        return self.repos.follows.ids()

    def is_following(self, channel_id: str) -> bool:
        return self.repos.follows.is_following(channel_id)

    def follow(self, channel: Channel) -> None:
        self.repos.follows.add(channel.id, channel.title, channel.avatar(88))
        self.follows_changed.emit()

    def unfollow(self, channel_id: str) -> None:
        self.repos.follows.remove(channel_id)
        self.follows_changed.emit()

    # ------------------------------------------------------------------ hidden
    def hide_video(self, video: Video) -> None:
        self.repos.hidden.hide("video", video.id, video.title)
        self.hidden_changed.emit()

    def hide_channel(self, channel_id: str, title: str = "") -> None:
        self.repos.hidden.hide("channel", channel_id, title)
        self.hidden_changed.emit()

    def unhide(self, kind: str, item_id: str) -> None:
        self.repos.hidden.unhide(kind, item_id)
        self.hidden_changed.emit()

    def hidden_video_ids(self) -> set[str]:
        return self.repos.hidden.ids("video")

    def hidden_channel_ids(self) -> set[str]:
        return self.repos.hidden.ids("channel")

    def hidden_entries(self, kind: str) -> list[tuple[str, str]]:
        return self.repos.hidden.entries(kind)

    def filter_hidden(self, videos: list[Video]) -> list[Video]:
        hidden_v, hidden_c = self.hidden_video_ids(), self.hidden_channel_ids()
        return [v for v in videos if v.id not in hidden_v and v.channel_id not in hidden_c]

    # ------------------------------------------------------------------ search history
    def add_search(self, query: str) -> None:
        if self.settings.get("search.save_history", True):
            self.repos.search_history.add(query)
            self.search_history_changed.emit()

    def search_history(self, prefix: str = "", limit: int = 8) -> list[str]:
        return self.repos.search_history.list(prefix, limit)

    def search_history_entries(self, limit: int = 200) -> list[tuple[str, float, int]]:
        return self.repos.search_history.entries(limit)

    def remove_search(self, query: str) -> None:
        self.repos.search_history.remove(query)
        self.search_history_changed.emit()

    def clear_search_history(self) -> None:
        self.repos.search_history.clear()
        self.search_history_changed.emit()

    # ------------------------------------------------------------------ export / import
    def export_data(self) -> dict[str, Any]:
        playlists = []
        for pl in self.playlists():
            playlists.append({
                "name": pl.name, "description": pl.description, "kind": pl.kind,
                "items": [e.data for e in self.repos.playlists.items(pl.id)],
            })
        return {
            "format": "novatube-export", "version": EXPORT_VERSION, "exported_at": time.time(),
            "settings": {k: v for k, v in self.settings.snapshot().items() if not k.startswith(("window.", "account."))},
            "playlists": playlists,
            "history": [e.data | {"_position": e.position, "_watched_at": e.watched_at}
                        for e in self.repos.history.list(limit=100000)],
            "follows": [{"channel_id": f.channel_id, "title": f.title, "avatar": f.avatar} for f in self.follows()],
            "search_history": [q for q, _t, _n in self.search_history_entries(10000)],
            "hidden": {k: self.hidden_entries(k) for k in ("video", "channel")},
        }

    def import_data(self, data: dict[str, Any]) -> str:
        if data.get("format") != "novatube-export":
            raise ValueError("This file isn't a NovaTube export.")
        counts = {"playlists": 0, "videos": 0, "history": 0, "follows": 0}
        for key, value in (data.get("settings") or {}).items():
            if key in self.settings.snapshot():
                self.settings.set(key, value)
        for pl in data.get("playlists") or []:
            if pl.get("kind") == "watch_later":
                pid = self.watch_later_id
            else:
                pid = self.repos.playlists.create(pl.get("name", "Imported playlist"), pl.get("description", ""))
                counts["playlists"] += 1
            for item in pl.get("items") or []:
                if item.get("id") and self.repos.playlists.add_item(pid, item):
                    counts["videos"] += 1
        for entry in reversed(data.get("history") or []):
            if entry.get("id"):
                clean = {k: v for k, v in entry.items() if not k.startswith("_")}
                self.repos.history.record_view(clean, Video.from_dict(clean).thumbnail(320))
                self.repos.history.update_progress(entry["id"], float(entry.get("_position", 0)), clean.get("duration"), False)
                counts["history"] += 1
        for follow in data.get("follows") or []:
            if follow.get("channel_id"):
                self.repos.follows.add(follow["channel_id"], follow.get("title", ""), follow.get("avatar", ""))
                counts["follows"] += 1
        for query in reversed(data.get("search_history") or []):
            self.repos.search_history.add(query)
        for kind, entries in (data.get("hidden") or {}).items():
            for item_id, label in entries:
                self.repos.hidden.hide(kind, item_id, label)
        self.history_changed.emit()
        self.playlists_changed.emit(-1)
        self.follows_changed.emit()
        self.hidden_changed.emit()
        self.search_history_changed.emit()
        return (f"Imported {counts['playlists']} playlists ({counts['videos']} videos), "
                f"{counts['history']} history entries and {counts['follows']} follows.")

    @staticmethod
    def dumps(data: dict[str, Any]) -> str:
        return json.dumps(data, ensure_ascii=False, indent=1)
