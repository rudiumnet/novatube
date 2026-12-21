"""Picture-in-picture: an always-on-top window that hosts the live player.

The same player widget is moved into this window (no reload, no new ad break), so playback
continues seamlessly while you browse NovaTube or use other apps.
"""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QVBoxLayout, QWidget

from novatube.ui.components.common import ElidedLabel, IconButton
from novatube.ui.themes import fonts, icons
from novatube.ui.window.frameless import FramelessGrips, apply_native_effects


class _Header(QFrame):
    def __init__(self, window: QWidget, parent: QWidget | None = None):
        super().__init__(parent)
        self.win = window
        self.setFixedHeight(40)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.childAt(event.position().toPoint()) is None:
            handle = self.win.windowHandle()
            if handle is not None:
                handle.startSystemMove()
            event.accept()
            return
        super().mousePressEvent(event)


class MiniPlayerWindow(QWidget):
    expand_requested = Signal()
    close_requested = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(None, Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setObjectName("Root")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setWindowTitle("NovaTube — mini player")
        self.setWindowIcon(icons.app_icon())
        self.setMinimumSize(QSize(360, 300))
        self.resize(520, 400)
        root = QVBoxLayout(self)
        root.setContentsMargins(6, 0, 6, 6)
        root.setSpacing(0)
        header = _Header(self)
        h = QHBoxLayout(header)
        h.setContentsMargins(8, 4, 2, 0)
        h.setSpacing(4)
        logo = QWidget()
        logo.setFixedSize(22, 22)
        logo.paintEvent = lambda _e, w=logo: _paint_logo(w)
        h.addWidget(logo)
        self.title = ElidedLabel("")
        self.title.setFont(fonts.ui_font(13, QFont.Weight.DemiBold))
        h.addWidget(self.title, 1)
        expand = IconButton("expand", "Back to the watch page", 30, 16)
        expand.clicked.connect(self.expand_requested)
        close = IconButton("close", "Close mini player", 30, 16)
        close.clicked.connect(self.close_requested)
        h.addWidget(expand)
        h.addWidget(close)
        root.addWidget(header)
        self.slot = QVBoxLayout()
        self.slot.setContentsMargins(0, 0, 0, 0)
        root.addLayout(self.slot, 1)
        self.grips = FramelessGrips(self)
        self.player = None
        self._placed = False

    def attach(self, player, title: str) -> None:
        self.player = player
        self.slot.addWidget(player)
        player.set_mode("mini")
        player.show()
        self.title.setText(title)
        if not self._placed:
            self._place()
        self.show()
        self.raise_()
        QTimer.singleShot(0, lambda: apply_native_effects(self))

    def detach(self):
        player, self.player = self.player, None
        if player is not None:
            self.slot.removeWidget(player)
        self.hide()
        return player

    def set_title(self, title: str) -> None:
        self.title.setText(title)

    def _place(self) -> None:
        screen = QApplication.primaryScreen().availableGeometry()
        self.move(screen.right() - self.width() - 28, screen.bottom() - self.height() - 28)
        self._placed = True

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.grips.update()

    def closeEvent(self, event) -> None:
        event.ignore()
        self.close_requested.emit()


def _paint_logo(widget: QWidget) -> None:
    from PySide6.QtGui import QPainter

    p = QPainter(widget)
    p.drawPixmap(0, 0, icons.logo_pixmap(22))
