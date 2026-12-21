"""Live theme switching (dark / light / follow system) and accent intensity."""
from __future__ import annotations

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPalette
from PySide6.QtWidgets import QApplication

from novatube.app.settings import Settings
from novatube.ui.themes import fonts, icons
from novatube.ui.themes.palette import DARK, INTENSITY, LIGHT, Palette
from novatube.ui.themes.qss import build_stylesheet

_instance: "ThemeManager | None" = None


def theme() -> "ThemeManager":
    if _instance is None:
        raise RuntimeError("ThemeManager has not been created")
    return _instance


class ThemeManager(QObject):
    changed = Signal()

    def __init__(self, settings: Settings, parent: QObject | None = None):
        super().__init__(parent)
        global _instance
        _instance = self
        self.settings = settings
        self._palette = DARK
        settings.changed.connect(self._on_setting)
        hints = QGuiApplication.styleHints()
        if hasattr(hints, "colorSchemeChanged"):
            hints.colorSchemeChanged.connect(lambda *_: self._on_setting("appearance.theme", None))
        self._resolve()

    # ------------------------------------------------------------------ state
    def _resolve(self) -> None:
        mode = self.settings.get("appearance.theme", "dark")
        if mode == "system":
            scheme = QGuiApplication.styleHints().colorScheme()
            self._palette = LIGHT if scheme == Qt.ColorScheme.Light else DARK
        else:
            self._palette = LIGHT if mode == "light" else DARK

    @property
    def palette(self) -> Palette:
        return self._palette

    @property
    def is_dark(self) -> bool:
        return self._palette.dark

    @property
    def intensity(self) -> float:
        return INTENSITY.get(self.settings.get("appearance.accent_intensity", "balanced"), 1.0)

    def color(self, name: str, alpha: float | None = None) -> QColor:
        c = QColor(getattr(self._palette, name))
        if alpha is not None:
            c.setAlphaF(max(0.0, min(1.0, alpha)))
        return c

    def accent(self, alpha: float = 1.0, scaled: bool = True) -> QColor:
        c = QColor(self._palette.accent)
        a = alpha * (self.intensity if scaled else 1.0)
        c.setAlphaF(max(0.0, min(1.0, a)))
        return c

    def icon(self, name: str, role: str = "text", size: int = 20, active_role: str | None = None, stroke: float = 2.0):
        active = getattr(self._palette, active_role) if active_role else None
        return icons.icon(name, getattr(self._palette, role), size, active, stroke)

    def pixmap(self, name: str, role: str = "text", size: int = 20, stroke: float = 2.0):
        return icons.pixmap(name, getattr(self._palette, role), size, 2.0, stroke)

    # ------------------------------------------------------------------ actions
    def toggle(self) -> None:
        self.settings.set("appearance.theme", "light" if self.is_dark else "dark")

    def apply(self) -> None:
        app = QApplication.instance()
        if app is None:
            return
        p = self._palette
        pal = QPalette()
        pal.setColor(QPalette.ColorRole.Window, QColor(p.bg))
        pal.setColor(QPalette.ColorRole.WindowText, QColor(p.text))
        pal.setColor(QPalette.ColorRole.Base, QColor(p.input_bg))
        pal.setColor(QPalette.ColorRole.AlternateBase, QColor(p.surface))
        pal.setColor(QPalette.ColorRole.Text, QColor(p.text))
        pal.setColor(QPalette.ColorRole.Button, QColor(p.card))
        pal.setColor(QPalette.ColorRole.ButtonText, QColor(p.text))
        pal.setColor(QPalette.ColorRole.Highlight, QColor(p.accent))
        pal.setColor(QPalette.ColorRole.HighlightedText, QColor(p.on_accent))
        pal.setColor(QPalette.ColorRole.ToolTipBase, QColor(p.elevated))
        pal.setColor(QPalette.ColorRole.ToolTipText, QColor(p.text))
        pal.setColor(QPalette.ColorRole.PlaceholderText, QColor(p.text_muted))
        pal.setColor(QPalette.ColorRole.Link, QColor(p.accent_fg))
        app.setPalette(pal)
        app.setStyleSheet(build_stylesheet(p, self.intensity, fonts.ui_family(), fonts.display_family()))
        self.changed.emit()

    def _on_setting(self, key: str, _value) -> None:
        if key in ("appearance.theme", "appearance.accent_intensity"):
            previous = self._palette
            self._resolve()
            if key == "appearance.accent_intensity" or previous is not self._palette:
                self.apply()
