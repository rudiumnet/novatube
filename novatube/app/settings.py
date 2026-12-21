"""Typed user settings persisted in SQLite, with change notifications."""
from __future__ import annotations

import copy
import logging
from typing import Any

from PySide6.QtCore import QObject, Signal

from novatube.database.repository import SettingsRepository

log = logging.getLogger(__name__)

DEFAULT_SHORTCUTS: dict[str, str] = {
    "player.play_pause": "Space",
    "player.play_pause_alt": "K",
    "player.seek_back": "Left",
    "player.seek_forward": "Right",
    "player.seek_back_long": "J",
    "player.seek_forward_long": "L",
    "player.volume_up": "Up",
    "player.volume_down": "Down",
    "player.mute": "M",
    "player.fullscreen": "F",
    "player.theater": "T",
    "player.mini": "I",
    "player.captions": "C",
    "player.next": "Shift+N",
    "player.previous": "Shift+P",
    "player.speed_up": "Shift+>",
    "player.speed_down": "Shift+<",
    "app.search": "Ctrl+K",
    "app.search_alt": "/",
    "app.back": "Alt+Left",
    "app.forward": "Alt+Right",
    "app.toggle_sidebar": "Ctrl+B",
    "app.toggle_theme": "Ctrl+Shift+L",
    "app.settings": "Ctrl+,",
    "app.refresh": "F5",
    "app.fullscreen_window": "F11",
}

DEFAULTS: dict[str, Any] = {
    # Appearance
    "appearance.theme": "dark",                # dark | light | system
    "appearance.accent_intensity": "balanced",  # subtle | balanced | vivid
    # Interface
    "interface.sidebar_collapsed": False,
    "interface.sidebar_mode": "remember",      # remember | expanded | collapsed
    "interface.collapse_on_watch": True,
    "interface.card_density": "comfortable",   # compact | comfortable | spacious
    "interface.show_featured": True,
    "interface.show_continue": True,
    "interface.region": "",                    # ISO 3166-1 alpha-2, "" = from system locale
    "interface.language": "",                  # hl parameter, "" = from system locale
    # Playback
    "playback.autoplay_next": True,
    "playback.resume": True,
    "playback.speed": 1.0,
    "playback.layout": "default",              # default | theater
    "playback.volume": 80,
    "playback.muted": False,
    "playback.captions": False,
    "playback.caption_lang": "",
    "playback.native_controls": False,
    "playback.privacy_mode": False,
    "playback.controls_autohide": 2.5,
    "playback.double_click": "fullscreen",     # fullscreen | none
    "playback.wheel": "volume",                # volume | seek | none
    "playback.visualizer": False,
    "playback.visualizer_gain": 1.0,
    "playback.visualizer_device": "",
    "playback.ambient": "subtle",              # off | subtle | strong
    "playback.dim_ui": False,
    "playback.pause_on_minimize": False,
    "playback.on_leave": "mini",               # mini | pause
    "playback.loop": False,
    # Search
    "search.suggestions_online": True,
    "search.save_history": True,
    "search.safe_search": "moderate",          # none | moderate | strict
    "search.default_sort": "relevance",
    "search.related_via_search": True,
    # Feed / recommendations
    "feed.interests": ["game development", "pc hardware", "minecraft"],
    "feed.categories": ["20", "28", "10"],
    "feed.weight.subscriptions": 1.0,
    "feed.weight.history": 0.8,
    "feed.weight.trending": 0.6,
    "feed.weight.interests": 0.7,
    "feed.hide_watched": False,
    "feed.hide_shorts": True,
    "feed.interest_searches": 2,
    # Notifications
    "notifications.new_uploads": True,
    "notifications.interval_min": 30,
    "notifications.desktop": False,
    # History
    "history.paused": False,
    # Shortcuts
    "shortcuts": copy.deepcopy(DEFAULT_SHORTCUTS),
    # Window (internal)
    "window.geometry": "",
    "window.maximized": False,
    # Account (non-secret part of the OAuth client configuration)
    "account.client_id": "",
    "onboarding.done": False,
}


class Settings(QObject):
    """Dictionary-like settings store. Emits ``changed(key, value)`` after each update."""

    changed = Signal(str, object)

    def __init__(self, repo: SettingsRepository | None, parent: QObject | None = None):
        super().__init__(parent)
        self._repo = repo
        self._values: dict[str, Any] = copy.deepcopy(DEFAULTS)
        if repo is not None:
            stored = repo.get_all()
            for key, value in stored.items():
                if key == "shortcuts" and isinstance(value, dict):
                    merged = copy.deepcopy(DEFAULT_SHORTCUTS)
                    merged.update({k: v for k, v in value.items() if k in DEFAULT_SHORTCUTS})
                    self._values[key] = merged
                else:
                    self._values[key] = value

    def get(self, key: str, default: Any = None) -> Any:
        if key in self._values:
            return copy.deepcopy(self._values[key]) if isinstance(self._values[key], (dict, list)) else self._values[key]
        return DEFAULTS.get(key, default)

    def __getitem__(self, key: str) -> Any:
        return self.get(key)

    def set(self, key: str, value: Any) -> None:
        if self._values.get(key) == value:
            return
        self._values[key] = copy.deepcopy(value)
        if self._repo is not None:
            try:
                self._repo.set(key, value)
            except Exception:  # never let persistence errors break the UI
                log.exception("Failed to persist setting %s", key)
        self.changed.emit(key, value)

    def reset(self, key: str | None = None) -> None:
        keys = [key] if key else [k for k in DEFAULTS if not k.startswith(("window.", "account.", "onboarding."))]
        for k in keys:
            if self._repo is not None:
                self._repo.delete(k)
            self.set(k, copy.deepcopy(DEFAULTS.get(k)))

    def shortcut(self, action: str) -> str:
        return self.get("shortcuts", {}).get(action, DEFAULT_SHORTCUTS.get(action, ""))

    def set_shortcut(self, action: str, sequence: str) -> None:
        shortcuts = self.get("shortcuts", {})
        shortcuts[action] = sequence
        self.set("shortcuts", shortcuts)

    def snapshot(self) -> dict[str, Any]:
        return copy.deepcopy(self._values)
