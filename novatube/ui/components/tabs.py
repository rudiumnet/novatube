"""Underlined text tabs (channel page) and pill tabs."""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QButtonGroup, QHBoxLayout, QWidget

from novatube.ui.themes import fonts, icons
from novatube.ui.themes.theme_manager import theme


class UnderlineTab(QAbstractButton):
    def __init__(self, text: str, icon_name: str = "", external: bool = False, parent: QWidget | None = None):
        super().__init__(parent)
        self.setText(text)
        self.icon_name = icon_name
        self.external = external
        self.setCheckable(not external)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._hover = False
        self.setFixedHeight(48)
        width = QFontMetrics(fonts.ui_font(17, QFont.Weight.DemiBold)).horizontalAdvance(text) if text else 0
        self.setFixedWidth(max(44, width + (40 if text else 0) + (18 if external else 0)))
        theme().changed.connect(self.update)

    def enterEvent(self, event) -> None:
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, _event) -> None:
        pal = theme().palette
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        active = self.isChecked()
        color = pal.text if (active or self._hover) else pal.text_secondary
        if self.icon_name and not self.text():
            p.drawPixmap(int(self.width() / 2 - 11), int(self.height() / 2 - 13), icons.pixmap(self.icon_name, color, 22))
        else:
            p.setFont(fonts.ui_font(17, QFont.Weight.DemiBold if active else QFont.Weight.Medium))
            p.setPen(QColor(color))
            rect = QRectF(0, 0, self.width() - (18 if self.external else 0), self.height() - 6)
            p.drawText(rect, Qt.AlignmentFlag.AlignCenter, self.text())
            if self.external:
                p.drawPixmap(int(rect.right() - 4), int(rect.center().y() - 6), icons.pixmap("external", color, 13))
        if active:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(pal.accent))
            p.drawRoundedRect(QRectF(14, self.height() - 4, self.width() - 28, 4), 2, 2)


class UnderlineTabs(QWidget):
    changed = Signal(str)
    external_clicked = Signal(str)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.layout_ = QHBoxLayout(self)
        self.layout_.setContentsMargins(0, 0, 0, 0)
        self.layout_.setSpacing(4)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.tabs: dict[str, UnderlineTab] = {}
        self.layout_.addStretch(1)
        theme().changed.connect(self.update)

    def add_tab(self, key: str, text: str, icon_name: str = "", external: bool = False) -> UnderlineTab:
        tab = UnderlineTab(text, icon_name, external)
        if external:
            tab.clicked.connect(lambda: self.external_clicked.emit(key))
        else:
            self.group.addButton(tab)
            tab.clicked.connect(lambda: self.changed.emit(key))
        self.layout_.insertWidget(self.layout_.count() - 1, tab)
        self.tabs[key] = tab
        return tab

    def set_current(self, key: str) -> None:
        tab = self.tabs.get(key)
        if tab is not None and tab.isCheckable():
            tab.setChecked(True)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setPen(QPen(QColor(theme().palette.border), 1))
        p.drawLine(0, self.height() - 1, self.width(), self.height() - 1)
