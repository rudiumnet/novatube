"""Navigation sidebar with expanded and collapsed modes."""
from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QButtonGroup, QFrame, QVBoxLayout, QWidget

from novatube.ui.themes import fonts, icons
from novatube.ui.themes.theme_manager import theme

EXPANDED = 248
COLLAPSED = 80

MAIN = [("home", "Home", "home"), ("subscriptions", "Subscriptions", "subscriptions"), ("discover", "Discover", "discover")]
LIBRARY = [("playlists", "Playlists", "playlists"), ("watch_later", "Watch Later", "clock"),
           ("history", "History", "history"), ("liked", "Liked Videos", "heart")]


class NavButton(QAbstractButton):
    def __init__(self, route: str, text: str, icon_name: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.route = route
        self.setText(text)
        self.icon_name = icon_name
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(48)
        self.collapsed = False
        self._hover = False
        theme().changed.connect(self.update)

    def set_collapsed(self, collapsed: bool) -> None:
        self.collapsed = collapsed
        self.setToolTip(self.text() if collapsed else "")
        self.update()

    def sizeHint(self) -> QSize:
        return QSize(EXPANDED - 24, 48)

    def enterEvent(self, event) -> None:
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, _event) -> None:
        t = theme()
        pal = t.palette
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        checked = self.isChecked()
        intensity = t.intensity
        if checked:
            if intensity < 0.8:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(t.accent(0.20, scaled=False))
                p.drawRoundedRect(r, 13, 13)
                p.setBrush(QColor(pal.accent))
                p.drawRoundedRect(QRectF(r.left(), r.top() + 11, 3.5, r.height() - 22), 2, 2)
            else:
                grad = QLinearGradient(r.topLeft(), r.topRight())
                grad.setColorAt(0, QColor("#FF2F39"))
                grad.setColorAt(1, QColor("#B90E17") if pal.dark else QColor("#E3141E"))
                p.setBrush(grad)
                pen = QPen(QColor(255, 120, 126, 200 if intensity > 1.2 else 140), 1.2)
                p.setPen(pen)
                p.drawRoundedRect(r, 13, 13)
        elif self._hover:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(pal.card_hover))
            p.drawRoundedRect(r, 13, 13)
        on_fill = checked and intensity >= 0.8
        color = pal.on_accent if on_fill else (pal.accent_fg if checked else (pal.text if self._hover else pal.text_secondary))
        if not checked and pal.dark and not self._hover:
            color = "#D6D7DC"
        icon_px = icons.pixmap(self.icon_name, color, 23, 2.0, 1.9)
        if self.collapsed:
            p.drawPixmap(int(r.center().x() - 11.5), int(r.center().y() - 11.5), icon_px)
            return
        p.drawPixmap(int(r.left() + 16), int(r.center().y() - 11.5), icon_px)
        font = fonts.ui_font(16, QFont.Weight.DemiBold if checked else QFont.Weight.Medium)
        p.setFont(font)
        p.setPen(QColor(color))
        p.drawText(r.adjusted(56, 0, -8, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text())


class SectionTitle(QWidget):
    def __init__(self, text: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.text = text
        self.collapsed = False
        self.setFixedHeight(34)
        theme().changed.connect(self.update)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        pal = theme().palette
        p.setPen(QPen(QColor(pal.border), 1))
        if self.collapsed:
            p.drawLine(18, self.height() // 2, self.width() - 18, self.height() // 2)
            return
        p.drawLine(14, 6, self.width() - 14, 6)
        f = fonts.ui_font(14, QFont.Weight.DemiBold)
        p.setFont(f)
        p.setPen(QColor(pal.text_muted if pal.dark else pal.text_secondary))
        p.drawText(QRectF(18, 12, self.width() - 20, 20), Qt.AlignmentFlag.AlignVCenter, self.text)


class Sidebar(QFrame):
    navigate = Signal(str)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("Sidebar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.collapsed = False
        self.setFixedWidth(EXPANDED)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 14, 12, 16)
        layout.setSpacing(4)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.buttons: dict[str, NavButton] = {}
        for route, text, icon in MAIN:
            layout.addWidget(self._button(route, text, icon))
        layout.addSpacing(6)
        self.section = SectionTitle("Library")
        layout.addWidget(self.section)
        for route, text, icon in LIBRARY:
            layout.addWidget(self._button(route, text, icon))
        layout.addStretch(1)
        layout.addWidget(self._button("settings", "Settings", "settings"))
        self._anim = QVariantAnimation(self, duration=170, easingCurve=QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(lambda v: self.setFixedWidth(int(v)))
        theme().changed.connect(self.update)

    def _button(self, route: str, text: str, icon: str) -> NavButton:
        btn = NavButton(route, text, icon)
        btn.clicked.connect(lambda: self.navigate.emit(route))
        self.group.addButton(btn)
        self.buttons[route] = btn
        return btn

    def set_active(self, route: str) -> None:
        btn = self.buttons.get(route)
        if btn is not None:
            btn.setChecked(True)
        else:
            self.group.setExclusive(False)
            for b in self.buttons.values():
                b.setChecked(False)
            self.group.setExclusive(True)

    def set_collapsed(self, collapsed: bool, animate: bool = True) -> None:
        if collapsed == self.collapsed and self.width() == (COLLAPSED if collapsed else EXPANDED):
            return
        self.collapsed = collapsed
        for b in self.buttons.values():
            b.set_collapsed(collapsed)
        self.section.collapsed = collapsed
        self.section.update()
        target = COLLAPSED if collapsed else EXPANDED
        if animate and self.isVisible():
            self._anim.stop()
            self._anim.setStartValue(self.width())
            self._anim.setEndValue(target)
            self._anim.start()
        else:
            self.setFixedWidth(target)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        t = theme()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        h, w = self.height(), self.width()
        base_y = h - 150
        strength = 0.35 if t.is_dark else 0.18
        for i, (alpha, amp, offset) in enumerate(((0.55, 34, 0), (0.35, 26, 16), (0.22, 20, 30))):
            path = QPainterPath()
            path.moveTo(0, base_y + offset + 40)
            path.cubicTo(QPointF(w * 0.35, base_y + offset - amp), QPointF(w * 0.6, base_y + offset + amp * 1.6),
                         QPointF(w + 10, base_y + offset - 10))
            pen = QPen(t.accent(alpha * strength), 1.4 + (2 - i) * 0.8)
            p.setPen(pen)
            p.drawPath(path)
        glow = QLinearGradient(0, h, 0, h - 220)
        glow.setColorAt(0, t.accent(0.10 * strength * 2))
        glow.setColorAt(1, QColor(0, 0, 0, 0))
        p.fillRect(QRectF(0, h - 220, w, 220), glow)
