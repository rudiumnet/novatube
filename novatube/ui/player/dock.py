"""The control dock under the video and the vertical quick-tools rail beside it."""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from novatube.ui.components.common import IconButton
from novatube.ui.player.controls import ProgressBar, TimeLabel, TransportCluster, VolumeControl, Visualizer
from novatube.ui.themes import fonts
from novatube.ui.themes.theme_manager import theme


class QuickToolsRail(QFrame):
    """Vertical pill of player tools: visualiser, captions, audio, enhancements."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFixedWidth(50)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(5, 12, 5, 12)
        layout.setSpacing(10)
        self.visualizer = IconButton("bars", "Audio visualiser", 40, 22, checkable=True)
        self.captions = IconButton("cc", "Captions (C)", 40, 22, checkable=True)
        self.audio = IconButton("music", "Audio options", 40, 22)
        self.enhance = IconButton("sparkles", "Enhancements", 40, 22)
        for button in (self.visualizer, self.captions, self.audio, self.enhance):
            layout.addWidget(button)
        layout.addStretch(1)
        theme().changed.connect(self.update)

    def paintEvent(self, _event) -> None:
        t = theme()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        h = min(self.height() - 2, 4 * 50 + 24)
        r = QRectF(1, 1, self.width() - 2, h)
        p.setPen(QPen(t.accent(0.35), 1.1))
        p.setBrush(QColor(t.palette.bg_deep if t.is_dark else t.palette.card))
        p.drawRoundedRect(r, 24, 24)


class ControlDock(QWidget):
    play_clicked = Signal()
    previous_clicked = Signal()
    next_clicked = Signal()
    seek_requested = Signal(float)
    volume_changed = Signal(int)
    mute_toggled = Signal()
    settings_clicked = Signal()
    mini_clicked = Signal()
    theater_clicked = Signal()
    fullscreen_clicked = Signal()
    expand_clicked = Signal()
    close_clicked = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.mode = "normal"
        root = QVBoxLayout(self)
        root.setContentsMargins(6, 2, 6, 2)
        root.setSpacing(0)
        self.progress = ProgressBar()
        self.progress.seek_requested.connect(self.seek_requested)
        root.addWidget(self.progress)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        self.volume = VolumeControl()
        self.volume.volume_changed.connect(self.volume_changed)
        self.volume.mute_toggled.connect(self.mute_toggled)
        row.addWidget(self.volume)
        self.viz_left = Visualizer(mirrored=True)
        row.addWidget(self.viz_left, 1)
        self.transport = TransportCluster()
        self.transport.play_clicked.connect(self.play_clicked)
        self.transport.previous_clicked.connect(self.previous_clicked)
        self.transport.next_clicked.connect(self.next_clicked)
        row.addWidget(self.transport)
        self.viz_right = Visualizer()
        row.addWidget(self.viz_right, 1)
        self.time = TimeLabel()
        row.addWidget(self.time)
        self.hd = QLabel("HD")
        self.hd.setToolTip("This video is available in HD. YouTube chooses the playback resolution automatically.")
        self.hd.setFont(fonts.ui_font(11, QFont.Weight.Bold))
        self.hd.setFixedSize(30, 20)
        self.hd.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(self.hd)
        self.settings = IconButton("settings", "Playback settings", 38, 22, role="text")
        self.settings.clicked.connect(self.settings_clicked)
        self.mini = IconButton("pip", "Mini player (I)", 38, 22, role="text")
        self.mini.clicked.connect(self.mini_clicked)
        self.theater = IconButton("theater", "Theater mode (T)", 38, 22, role="text")
        self.theater.clicked.connect(self.theater_clicked)
        self.fullscreen = IconButton("fullscreen", "Fullscreen (F)", 38, 22, role="text")
        self.fullscreen.clicked.connect(self.fullscreen_clicked)
        self.expand = IconButton("expand", "Back to the watch page", 34, 18, role="text")
        self.expand.clicked.connect(self.expand_clicked)
        self.close_btn = IconButton("close", "Close player", 34, 18, role="text")
        self.close_btn.clicked.connect(self.close_clicked)
        for button in (self.settings, self.mini, self.theater, self.fullscreen, self.expand, self.close_btn):
            row.addWidget(button)
        root.addLayout(row)
        self._style_hd()
        theme().changed.connect(self._style_hd)
        self.set_mode("normal")

    def _style_hd(self) -> None:
        pal = theme().palette
        self.hd.setStyleSheet(f"color: {pal.text}; border: 1px solid {pal.border_strong}; border-radius: 5px;")

    def set_mode(self, mode: str) -> None:
        self.mode = mode
        mini = mode == "mini"
        self.volume.slider.setVisible(not mini)
        for w in (self.viz_left, self.viz_right):
            w.setVisible(not mini)
        for w in (self.settings, self.mini, self.theater, self.fullscreen):
            w.setVisible(not mini)
        # The mini-player window's header already offers expand/close.
        self.expand.setVisible(False)
        self.close_btn.setVisible(False)
        self.hd.setVisible(not mini and self.hd.property("hd") is True)
        self.transport.compact = mini
        self.transport.setFixedSize(*( (170, 46) if mini else (214, 58)))
        self.fullscreen.set_icon_name("fullscreen-exit" if mode == "fullscreen" else "fullscreen")
        self.fullscreen.setToolTip("Exit fullscreen (F / Esc)" if mode == "fullscreen" else "Fullscreen (F)")
        self.theater.set_icon_name("theater-exit" if mode == "theater" else "theater")
        self.theater.setToolTip("Default view (T)" if mode == "theater" else "Theater mode (T)")
        self.setFixedHeight(80 if not mini else 66)

    def set_hd(self, hd: bool) -> None:
        self.hd.setProperty("hd", hd)
        self.hd.setVisible(hd and self.mode != "mini")
