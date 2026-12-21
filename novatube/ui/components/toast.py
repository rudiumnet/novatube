"""Transient notifications shown at the bottom of the content area."""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QEasingCurve, QObject, QPropertyAnimation, QTimer
from PySide6.QtWidgets import QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QWidget

from novatube.ui.components.common import Button, IconButton, label
from novatube.ui.themes.theme_manager import theme


class Toast(QFrame):
    def __init__(self, host: QWidget, text: str, kind: str, action_text: str, action: Callable[[], None] | None,
                 on_close: Callable[["Toast"], None]):
        super().__init__(host)
        self.setObjectName("Toast")
        self._on_close = on_close
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 10, 8, 10)
        layout.setSpacing(10)
        icon_name, role = {"error": ("alert", "danger"), "success": ("check-circle", "success")}.get(kind, ("info", "accent_fg"))
        icon = QLabel()
        icon.setPixmap(theme().pixmap(icon_name, role, 20))
        layout.addWidget(icon)
        text_label = label(text, wrap=True)
        text_label.setMaximumWidth(460)
        layout.addWidget(text_label, 1)
        if action_text and action:
            btn = Button(action_text, "link")
            btn.clicked.connect(lambda: (action(), self.dismiss()))
            layout.addWidget(btn)
        close = IconButton("close", "Dismiss", 26, 14)
        close.clicked.connect(self.dismiss)
        layout.addWidget(close)
        self.effect = QGraphicsOpacityEffect(self)
        self.effect.setOpacity(0.0)
        self.setGraphicsEffect(self.effect)
        self.anim = QPropertyAnimation(self.effect, b"opacity", self)
        self.anim.setDuration(180)
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.dismiss)
        self.timer.start(5500 if kind == "error" or action_text else 3500)
        self._closing = False

    def appear(self) -> None:
        self.show()
        self.raise_()
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.start()

    def dismiss(self) -> None:
        if self._closing:
            return
        self._closing = True
        self.anim.stop()
        self.anim.setStartValue(self.effect.opacity())
        self.anim.setEndValue(0.0)
        self.anim.finished.connect(lambda: self._on_close(self))
        self.anim.start()

    def enterEvent(self, event) -> None:
        self.timer.stop()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        if not self._closing:
            self.timer.start(2500)
        super().leaveEvent(event)


class ToastManager(QObject):
    def __init__(self, host: QWidget):
        super().__init__(host)
        self.host = host
        self.toasts: list[Toast] = []
        host.installEventFilter(self)

    def show(self, text: str, kind: str = "info", action_text: str = "", action: Callable[[], None] | None = None) -> None:
        if self.toasts and self.toasts[-1].findChild(QLabel) is not None:
            pass
        while len(self.toasts) >= 3:
            old = self.toasts.pop(0)
            old.hide()
            old.deleteLater()
        toast = Toast(self.host, text, kind, action_text, action, self._remove)
        self.toasts.append(toast)
        toast.adjustSize()
        self._layout()
        toast.appear()

    def _remove(self, toast: Toast) -> None:
        if toast in self.toasts:
            self.toasts.remove(toast)
        toast.hide()
        toast.deleteLater()
        self._layout()

    def _layout(self) -> None:
        y = self.host.height() - 28
        for toast in reversed(self.toasts):
            toast.adjustSize()
            w = min(toast.sizeHint().width(), self.host.width() - 40)
            h = toast.sizeHint().height()
            y -= h
            toast.setGeometry((self.host.width() - w) // 2, y, w, h)
            toast.raise_()
            y -= 10

    def eventFilter(self, obj, event) -> bool:
        if obj is self.host and event.type() == event.Type.Resize:
            self._layout()
        return False
