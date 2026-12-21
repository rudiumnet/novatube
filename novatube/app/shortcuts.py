"""Configurable keyboard shortcuts.

Implemented with application-wide QShortcuts (not an application event filter: a Python
event filter on QApplication crashes Qt WebEngine under PySide6). Text fields keep their
normal typing behaviour because Qt lets focused editors override shortcuts.
"""
from __future__ import annotations

import logging
from typing import Callable

from PySide6.QtCore import QObject, Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractSpinBox, QApplication, QComboBox, QKeySequenceEdit, QLineEdit, QPlainTextEdit, QTextEdit, QWidget,
)

from novatube.app.settings import DEFAULT_SHORTCUTS, Settings

log = logging.getLogger(__name__)

LABELS: dict[str, str] = {
    "player.play_pause": "Play / pause",
    "player.play_pause_alt": "Play / pause (alternate)",
    "player.seek_back": "Back 5 seconds",
    "player.seek_forward": "Forward 5 seconds",
    "player.seek_back_long": "Back 10 seconds",
    "player.seek_forward_long": "Forward 10 seconds",
    "player.volume_up": "Volume up",
    "player.volume_down": "Volume down",
    "player.mute": "Mute / unmute",
    "player.fullscreen": "Fullscreen",
    "player.theater": "Theater mode",
    "player.mini": "Mini player (picture-in-picture)",
    "player.captions": "Captions on / off",
    "player.next": "Next video",
    "player.previous": "Previous video",
    "player.speed_up": "Faster playback",
    "player.speed_down": "Slower playback",
    "app.search": "Focus search",
    "app.search_alt": "Focus search (alternate)",
    "app.back": "Go back",
    "app.forward": "Go forward",
    "app.toggle_sidebar": "Collapse / expand sidebar",
    "app.toggle_theme": "Toggle dark / light theme",
    "app.settings": "Open settings",
    "app.refresh": "Refresh page",
    "app.fullscreen_window": "Fullscreen window",
}

_TEXT_INPUTS = (QLineEdit, QTextEdit, QPlainTextEdit, QAbstractSpinBox, QKeySequenceEdit, QComboBox)
_REPEATABLE = {"player.seek_back", "player.seek_forward", "player.seek_back_long", "player.seek_forward_long",
               "player.volume_up", "player.volume_down"}


def combination(sequence: str) -> int | None:
    seq = QKeySequence(sequence, QKeySequence.SequenceFormat.PortableText)
    if seq.isEmpty():
        return None
    return seq[0].toCombined()


class ShortcutManager(QObject):
    def __init__(self, settings: Settings, host: QWidget):
        super().__init__(host)
        self.settings = settings
        self.host = host
        self._callbacks: dict[str, Callable[[], None]] = {}
        self._shortcuts: list[tuple[QShortcut, str]] = []
        self.player_active: Callable[[], bool] = lambda: False
        self.escape_active: Callable[[], bool] = lambda: False
        self.digit_seek: Callable[[int], None] | None = None
        self.windows: list = []  # kept for API compatibility (shortcuts are application-wide)
        self._rebuild_timer = QTimer(self, singleShot=True, interval=0)
        self._rebuild_timer.timeout.connect(self.rebuild)
        settings.changed.connect(self._setting_changed)

    def _setting_changed(self, key: str, _value) -> None:
        if key == "shortcuts":
            self._rebuild_timer.start()

    def register(self, action: str, callback: Callable[[], None]) -> None:
        self._callbacks[action] = callback
        self._rebuild_timer.start()

    def rebuild(self) -> None:
        for shortcut, _action in self._shortcuts:
            shortcut.setEnabled(False)
            shortcut.deleteLater()
        self._shortcuts = []
        shortcuts = self.settings.get("shortcuts", DEFAULT_SHORTCUTS)
        used: set[int] = set()
        for action, sequence in shortcuts.items():
            if action not in self._callbacks or not sequence:
                continue
            combo = combination(sequence)
            if combo is None or combo in used:
                continue
            used.add(combo)
            self._make(QKeySequence(sequence, QKeySequence.SequenceFormat.PortableText), action)
        if self.digit_seek is not None:
            for digit in range(10):
                seq = QKeySequence(str(digit))
                if seq[0].toCombined() not in used:
                    self._make(seq, f"digit.{digit}")
        if "escape" in self._callbacks:
            self._make(QKeySequence(Qt.Key.Key_Escape), "escape")
        self.refresh_scope()

    def refresh_scope(self) -> None:
        """Player shortcuts are only enabled while a player is on screen, so Space / arrow keys keep their
        normal meaning (scrolling, buttons) everywhere else. Escape is only taken in fullscreen."""
        player = bool(self.player_active())
        escape = bool(self.escape_active())
        for shortcut, action in self._shortcuts:
            if action == "escape":
                shortcut.setEnabled(escape)
            elif action.startswith(("player.", "digit.")):
                shortcut.setEnabled(player)

    def _make(self, sequence: QKeySequence, action: str) -> None:
        shortcut = QShortcut(sequence, self.host)
        shortcut.setContext(Qt.ShortcutContext.ApplicationShortcut)
        shortcut.setAutoRepeat(action in _REPEATABLE)
        shortcut.activated.connect(lambda a=action: self._trigger(a))
        self._shortcuts.append((shortcut, action))

    def _trigger(self, action: str) -> None:
        player_scope = action.startswith(("player.", "digit.")) or action == "escape"
        if player_scope:
            if not self.player_active():
                return
            if isinstance(QApplication.focusWidget(), _TEXT_INPUTS) and action != "escape":
                return
        try:
            if action.startswith("digit."):
                if self.digit_seek is not None:
                    self.digit_seek(int(action.split(".")[1]))
                return
            callback = self._callbacks.get(action)
            if callback is not None:
                callback()
        except Exception:
            log.exception("Shortcut %s failed", action)

    def conflicts(self) -> dict[str, list[str]]:
        seen: dict[int, list[str]] = {}
        for action, sequence in self.settings.get("shortcuts", {}).items():
            combo = combination(sequence) if sequence else None
            if combo is not None:
                seen.setdefault(combo, []).append(action)
        return {QKeySequence(k).toString(QKeySequence.SequenceFormat.NativeText): v for k, v in seen.items() if len(v) > 1}
