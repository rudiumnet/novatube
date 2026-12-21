"""Reusable widgets that make up NovaTube's design language."""
from __future__ import annotations

import hashlib
from typing import Any, Callable, Iterable

from PySide6.QtCore import (
    QEasingCurve, QPoint, QRect, QRectF, QSize, Qt, QTimer, QVariantAnimation, Signal,
)
from PySide6.QtGui import (
    QColor, QFont, QFontMetrics, QIcon, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QTextLayout,
)
from PySide6.QtWidgets import (
    QAbstractButton, QApplication, QButtonGroup, QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel,
    QPushButton, QSizePolicy, QToolButton, QVBoxLayout, QWidget,
)

from novatube.ui.themes import fonts, icons
from novatube.ui.themes.theme_manager import theme


def repolish(widget: QWidget) -> None:
    widget.style().unpolish(widget)
    widget.style().polish(widget)
    widget.update()


def set_role(label: QLabel, role: str | None) -> None:
    label.setProperty("role", role or "")
    repolish(label)


def hbox(*widgets: QWidget | None, spacing: int = 8, margins: tuple[int, int, int, int] = (0, 0, 0, 0)) -> QHBoxLayout:
    layout = QHBoxLayout()
    layout.setSpacing(spacing)
    layout.setContentsMargins(*margins)
    for w in widgets:
        if w is None:
            layout.addStretch(1)
        else:
            layout.addWidget(w)
    return layout


def vbox(*widgets: QWidget | None, spacing: int = 8, margins: tuple[int, int, int, int] = (0, 0, 0, 0)) -> QVBoxLayout:
    layout = QVBoxLayout()
    layout.setSpacing(spacing)
    layout.setContentsMargins(*margins)
    for w in widgets:
        if w is None:
            layout.addStretch(1)
        else:
            layout.addWidget(w)
    return layout


def label(text: str = "", role: str | None = None, wrap: bool = False, selectable: bool = False,
          parent: QWidget | None = None) -> QLabel:
    lbl = QLabel(text, parent)
    if role:
        lbl.setProperty("role", role)
    lbl.setWordWrap(wrap)
    if selectable:
        lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return lbl


def clear_layout(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget is not None:
            widget.hide()
            widget.deleteLater()
        elif item.layout() is not None:
            clear_layout(item.layout())


def color_for(text: str) -> QColor:
    digest = hashlib.md5((text or "?").encode("utf-8")).digest()
    hue = digest[0] / 255 * 360
    return QColor.fromHsl(int(hue), 140, 90)


# ---------------------------------------------------------------------------- buttons
class IconButton(QToolButton):
    """Flat icon button whose glyph follows the theme (normal / hover / checked colors)."""

    def __init__(self, icon_name: str, tooltip: str = "", size: int = 36, icon_size: int = 20,
                 role: str = "text_secondary", hover_role: str = "text", active_role: str = "accent_fg",
                 checkable: bool = False, circle: bool = False, parent: QWidget | None = None):
        super().__init__(parent)
        self._icon_name = icon_name
        self._role, self._hover_role, self._active_role = role, hover_role, active_role
        self._icon_size = icon_size
        self.setFixedSize(size, size)
        self.setIconSize(QSize(icon_size, icon_size))
        self.setToolTip(tooltip)
        self.setCheckable(checkable)
        self.setAutoRaise(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        if circle:
            self.setStyleSheet(f"QToolButton {{ border-radius: {size // 2}px; }}")
        theme().changed.connect(self.refresh_icon)
        self.refresh_icon()

    def set_icon_name(self, name: str) -> None:
        if name != self._icon_name:
            self._icon_name = name
            self.refresh_icon()

    def icon_name(self) -> str:
        return self._icon_name

    def set_roles(self, role: str | None = None, hover_role: str | None = None, active_role: str | None = None) -> None:
        self._role = role or self._role
        self._hover_role = hover_role or self._hover_role
        self._active_role = active_role or self._active_role
        self.refresh_icon()

    def refresh_icon(self) -> None:
        p = theme().palette
        ico = QIcon()
        for dpr in (1.0, 2.0):
            normal = icons.pixmap(self._icon_name, getattr(p, self._role), self._icon_size, dpr)
            hover = icons.pixmap(self._icon_name, getattr(p, self._hover_role), self._icon_size, dpr)
            ico.addPixmap(normal, QIcon.Mode.Normal, QIcon.State.Off)
            ico.addPixmap(hover, QIcon.Mode.Active, QIcon.State.Off)
            ico.addPixmap(icons.pixmap(self._icon_name, p.text_muted, self._icon_size, dpr), QIcon.Mode.Disabled, QIcon.State.Off)
            if self.isCheckable():
                on = icons.pixmap(self._icon_name, getattr(p, self._active_role), self._icon_size, dpr)
                ico.addPixmap(on, QIcon.Mode.Normal, QIcon.State.On)
                ico.addPixmap(on, QIcon.Mode.Active, QIcon.State.On)
        self.setIcon(ico)


def escape_mnemonic(text: str) -> str:
    """Show '&' literally in button captions (Qt would treat it as a keyboard mnemonic)."""
    return text if "&&" in text else text.replace("&", "&&")


class Button(QPushButton):
    """Text button with optional theme-aware icon. Variants: primary, outline, outline-accent, ghost, link, danger, chip."""

    def __init__(self, text: str = "", variant: str | None = None, icon_name: str | None = None,
                 size: str | None = None, icon_size: int = 18, parent: QWidget | None = None,
                 icon_color: str | None = None):
        super().__init__(escape_mnemonic(text), parent)
        self._icon_name = icon_name
        self._icon_size = icon_size
        self._icon_color = icon_color
        if variant:
            self.setProperty("variant", variant)
        if size:
            self.setProperty("sz", size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setIconSize(QSize(icon_size, icon_size))
        theme().changed.connect(self.refresh_icon)
        self.refresh_icon()

    def setText(self, text: str) -> None:  # noqa: N802 (Qt naming)
        super().setText(escape_mnemonic(text))

    def set_variant(self, variant: str | None) -> None:
        self.setProperty("variant", variant or "")
        repolish(self)
        self.refresh_icon()

    def set_icon_name(self, name: str | None) -> None:
        self._icon_name = name
        self.refresh_icon()

    def refresh_icon(self) -> None:
        if not self._icon_name:
            self.setIcon(QIcon())
            return
        p = theme().palette
        variant = self.property("variant") or ""
        color = p.on_accent if variant == "primary" else (p.accent_fg if variant in ("link",) else p.text)
        if variant == "danger":
            color = p.danger
        if self._icon_color:
            color = self._icon_color
        ico = QIcon()
        for dpr in (1.0, 2.0):
            ico.addPixmap(icons.pixmap(self._icon_name, color, self._icon_size, dpr))
            ico.addPixmap(icons.pixmap(self._icon_name, p.on_accent, self._icon_size, dpr), QIcon.Mode.Normal, QIcon.State.On)
        self.setIcon(ico)


class ToggleSwitch(QAbstractButton):
    def __init__(self, checked: bool = False, parent: QWidget | None = None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._pos = 1.0 if checked else 0.0
        self._anim = QVariantAnimation(self, duration=140, easingCurve=QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._set_pos)
        self.toggled.connect(self._animate)
        theme().changed.connect(self.update)

    def sizeHint(self) -> QSize:
        return QSize(44, 24)

    def _set_pos(self, value) -> None:
        self._pos = float(value)
        self.update()

    def _animate(self, checked: bool) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(1.0 if checked else 0.0)
        self._anim.start()

    def paintEvent(self, _event) -> None:
        t = theme()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(1, (self.height() - 22) / 2, 42, 22)
        off = t.color("border_strong")
        on = t.color("accent")
        track = QColor(
            int(off.red() + (on.red() - off.red()) * self._pos),
            int(off.green() + (on.green() - off.green()) * self._pos),
            int(off.blue() + (on.blue() - off.blue()) * self._pos),
        )
        if not self.isEnabled():
            track.setAlphaF(0.4)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(track)
        p.drawRoundedRect(r, 11, 11)
        knob_x = r.left() + 3 + (r.width() - 22) * self._pos
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QRectF(knob_x, r.top() + 3, 16, 16))


class SegmentedControl(QWidget):
    changed = Signal(object)

    def __init__(self, options: Iterable[tuple[Any, str]], value: Any = None, parent: QWidget | None = None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._values: list[Any] = []
        for i, (val, text) in enumerate(options):
            btn = QPushButton(text)
            btn.setProperty("variant", "chip")
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self._group.addButton(btn, i)
            self._values.append(val)
            layout.addWidget(btn)
        layout.addStretch(1)
        self._group.idClicked.connect(lambda i: self.changed.emit(self._values[i]))
        self.set_value(value if value is not None else (self._values[0] if self._values else None))

    def value(self) -> Any:
        i = self._group.checkedId()
        return self._values[i] if 0 <= i < len(self._values) else None

    def set_value(self, value: Any) -> None:
        for i, val in enumerate(self._values):
            if val == value:
                self._group.button(i).setChecked(True)
                return


# ---------------------------------------------------------------------------- text
class ClampLabel(QWidget):
    """Word-wrapped text limited to ``max_lines`` with an ellipsis on the last line."""

    clicked = Signal()

    def __init__(self, text: str = "", max_lines: int = 2, font: QFont | None = None, role: str = "text",
                 clickable: bool = False, parent: QWidget | None = None):
        super().__init__(parent)
        self._text = text
        self._max_lines = max_lines
        self._font = font or fonts.ui_font(15, QFont.Weight.DemiBold)
        self._role = role
        self._hover = False
        self._clickable = clickable
        self._cache: tuple[int, list[str]] | None = None
        sp = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        sp.setHeightForWidth(True)
        self.setSizePolicy(sp)
        if clickable:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        theme().changed.connect(self.update)

    def setText(self, text: str) -> None:
        self._text = text or ""
        self._cache = None
        self.setToolTip(self._text if len(self._text) > 40 else "")
        self.updateGeometry()
        self.update()

    def text(self) -> str:
        return self._text

    def set_role(self, role: str) -> None:
        self._role = role
        self.update()

    def set_max_lines(self, n: int) -> None:
        self._max_lines = n
        self._cache = None
        self.updateGeometry()
        self.update()

    def _lines(self, width: int) -> list[str]:
        if width <= 0:
            return []
        if self._cache and self._cache[0] == width:
            return self._cache[1]
        fm = QFontMetrics(self._font)
        lines: list[str] = []
        paragraphs = self._text.split("\n")
        for p_index, paragraph in enumerate(paragraphs):
            layout = QTextLayout(paragraph, self._font)
            layout.beginLayout()
            spans: list[tuple[int, int]] = []
            while True:
                line = layout.createLine()
                if not line.isValid():
                    break
                line.setLineWidth(width)
                spans.append((line.textStart(), line.textLength()))
            layout.endLayout()
            if not spans:
                spans = [(0, 0)]
            for i, (start, length) in enumerate(spans):
                more_after = i < len(spans) - 1 or p_index < len(paragraphs) - 1
                if len(lines) == self._max_lines - 1 and more_after:
                    rest = " ".join([paragraph[start:]] + paragraphs[p_index + 1:]).strip()
                    lines.append(fm.elidedText(rest, Qt.TextElideMode.ElideRight, width))
                    self._cache = (width, lines)
                    return lines
                lines.append(paragraph[start:start + length])
                if len(lines) >= self._max_lines:
                    self._cache = (width, lines)
                    return lines
        self._cache = (width, lines)
        return lines

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        fm = QFontMetrics(self._font)
        n = max(1, len(self._lines(width)))
        return n * fm.lineSpacing()

    def sizeHint(self) -> QSize:
        fm = QFontMetrics(self._font)
        return QSize(min(360, fm.horizontalAdvance(self._text) + 2), fm.lineSpacing() * min(self._max_lines, 1))

    def minimumSizeHint(self) -> QSize:
        return QSize(40, QFontMetrics(self._font).lineSpacing())

    def resizeEvent(self, event) -> None:
        self._cache = None
        super().resizeEvent(event)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        p.setFont(self._font)
        color = theme().color(self._role)
        if self._hover and self._clickable:
            color = theme().color("text")
        p.setPen(color)
        fm = QFontMetrics(self._font)
        y = fm.ascent()
        for line in self._lines(self.width()):
            p.drawText(0, y, line)
            y += fm.lineSpacing()

    def enterEvent(self, event) -> None:
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self._clickable and event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)


class LinkLabel(QLabel):
    """Single-line clickable text (channel names etc.)."""

    clicked = Signal()

    def __init__(self, text: str = "", role: str = "secondary", parent: QWidget | None = None):
        super().__init__(text, parent)
        self.setProperty("role", role)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def enterEvent(self, event) -> None:
        f = self.font()
        f.setUnderline(True)
        self.setFont(f)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        f = self.font()
        f.setUnderline(False)
        self.setFont(f)
        super().leaveEvent(event)


class ElidedLabel(QLabel):
    """Single line that elides instead of growing the layout."""

    def __init__(self, text: str = "", role: str | None = None, parent: QWidget | None = None):
        super().__init__(parent)
        self._full = text
        if role:
            self.setProperty("role", role)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setMinimumWidth(10)
        self.setText(text)

    def setText(self, text: str) -> None:  # noqa: N802 (Qt naming)
        self._full = text or ""
        self._update_text()

    def full_text(self) -> str:
        return self._full

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._update_text()

    def _update_text(self) -> None:
        fm = QFontMetrics(self.font())
        super().setText(fm.elidedText(self._full, Qt.TextElideMode.ElideRight, max(10, self.width())))
        self.setToolTip(self._full if fm.horizontalAdvance(self._full) > self.width() else "")


class SlashMark(QWidget):
    """The '//' accent used before section titles."""

    def __init__(self, height: int = 26, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFixedSize(int(height * 0.95), height)
        theme().changed.connect(self.update)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        h = self.height()
        w = h * 0.22
        for i, alpha in ((0, 1.0), (1, 0.75)):
            x = i * w * 1.75
            path = QPainterPath()
            path.moveTo(x + h * 0.35, 0)
            path.lineTo(x + h * 0.35 + w, 0)
            path.lineTo(x + w, h)
            path.lineTo(x, h)
            path.closeSubpath()
            p.fillPath(path, theme().accent(alpha, scaled=False))


class SectionHeader(QWidget):
    def __init__(self, title: str, subtitle: str = "", parent: QWidget | None = None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        layout.addWidget(SlashMark(24))
        self.title = QLabel(title)
        self.title.setFont(fonts.display_font(25))
        layout.addWidget(self.title)
        if subtitle:
            sub = label(subtitle, "muted")
            layout.addWidget(sub, 0, Qt.AlignmentFlag.AlignBottom)
        layout.addStretch(1)
        self.right = QHBoxLayout()
        self.right.setSpacing(6)
        layout.addLayout(self.right)

    def add_action(self, widget: QWidget) -> QWidget:
        self.right.addWidget(widget)
        return widget


class Divider(QFrame):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("Divider")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setFixedHeight(1)


# ---------------------------------------------------------------------------- images
def draw_cover(painter: QPainter, rect: QRectF, pixmap: QPixmap) -> None:
    """Draw ``pixmap`` scaled to fill ``rect`` (center crop)."""
    if pixmap.isNull():
        return
    dpr = pixmap.devicePixelRatio() or 1.0
    pw, ph = pixmap.width() / dpr, pixmap.height() / dpr
    scale = max(rect.width() / pw, rect.height() / ph)
    sw, sh = rect.width() / scale, rect.height() / scale
    source = QRectF((pw - sw) / 2 * dpr, (ph - sh) / 2 * dpr, sw * dpr, sh * dpr)
    painter.drawPixmap(rect, pixmap, source)


class Avatar(QWidget):
    clicked = Signal()

    def __init__(self, ctx, size: int = 36, ring: bool = True, parent: QWidget | None = None):
        super().__init__(parent)
        self.ctx = ctx
        self._size = size
        self._ring = ring
        self._pixmap: QPixmap | None = None
        self._name = ""
        self._url = ""
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        theme().changed.connect(self.update)

    def set_source(self, url: str, name: str = "") -> None:
        self._name = name
        if url == self._url and self._pixmap is not None:
            return
        self._url = url
        self._pixmap = None
        self.update()
        if url:
            self.ctx.images.load(url, self._loaded, owner=self, max_side=max(96, self._size * 2))

    def _loaded(self, pixmap: QPixmap) -> None:
        self._pixmap = pixmap
        self.update()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        inset = 2.0 if self._ring else 0.0
        r = QRectF(inset, inset, self.width() - 2 * inset, self.height() - 2 * inset)
        path = QPainterPath()
        path.addEllipse(r)
        p.save()
        p.setClipPath(path)
        if self._pixmap is not None:
            draw_cover(p, r, self._pixmap)
        else:
            base = color_for(self._name) if self._name else theme().color("card_hover")
            grad = QLinearGradient(r.topLeft(), r.bottomRight())
            grad.setColorAt(0, base.lighter(130))
            grad.setColorAt(1, base.darker(130))
            p.fillPath(path, grad)
            words = [w for w in self._name.split() if w[:1].isalnum()]
            initials = "".join(w[0] for w in words[:2]).upper()
            if initials:
                f = fonts.ui_font(max(10, int(self._size * 0.36)), QFont.Weight.Bold)
                p.setFont(f)
                p.setPen(QColor("#FFFFFF"))
                p.drawText(r, Qt.AlignmentFlag.AlignCenter, initials)
            else:
                size = int(r.width() * 0.56)
                p.drawPixmap(int(r.center().x() - size / 2), int(r.center().y() - size / 2),
                             icons.pixmap("user", "#FFFFFF", size, 2.0))
        p.restore()
        if self._ring:
            pen = QPen(theme().accent(0.75), 1.6)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QRectF(0.9, 0.9, self.width() - 1.8, self.height() - 1.8))


# ---------------------------------------------------------------------------- feedback
class Spinner(QWidget):
    def __init__(self, size: int = 32, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self._angle = 0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)

    def _tick(self) -> None:
        self._angle = (self._angle + 8) % 360
        self.update()

    def showEvent(self, event) -> None:
        self._timer.start(16)
        super().showEvent(event)

    def hideEvent(self, event) -> None:
        self._timer.stop()
        super().hideEvent(event)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(3, 3, self.width() - 6, self.height() - 6)
        p.setPen(QPen(theme().color("border_strong"), 3))
        p.drawEllipse(r)
        pen = QPen(theme().color("accent"), 3)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawArc(r, -self._angle * 16, 100 * 16)


class StateView(QWidget):
    """Centered loading / empty / error message with an optional action."""

    def __init__(self, parent: QWidget | None = None, min_height: int = 260):
        super().__init__(parent)
        self.setMinimumHeight(min_height)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(10)
        layout.addStretch(1)
        self.spinner = Spinner(36)
        self.icon = QLabel()
        self.icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title = label("", "h3")
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.text = label("", "secondary", wrap=True)
        self.text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.text.setMaximumWidth(520)
        self.text.setTextFormat(Qt.TextFormat.RichText)
        self.text.setOpenExternalLinks(True)
        self.button = Button("", "primary")
        self.secondary = Button("", "outline")
        for w in (self.spinner, self.icon, self.title):
            layout.addWidget(w, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(self.text, 0, Qt.AlignmentFlag.AlignHCenter)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(self.button)
        buttons.addWidget(self.secondary)
        buttons.addStretch(1)
        layout.addSpacing(6)
        layout.addLayout(buttons)
        layout.addStretch(2)
        self._action: Callable[[], None] | None = None
        self._secondary_action: Callable[[], None] | None = None
        self.button.clicked.connect(lambda: self._action and self._action())
        self.secondary.clicked.connect(lambda: self._secondary_action and self._secondary_action())
        self._icon_name = ""
        self._icon_role = "text_muted"
        theme().changed.connect(self._refresh_icon)
        self.show_loading()

    def _refresh_icon(self) -> None:
        if self._icon_name:
            self.icon.setPixmap(theme().pixmap(self._icon_name, self._icon_role, 48, stroke=1.6))

    def _set(self, *, loading=False, icon="", icon_role="text_muted", title="", text="", action_text="",
             action=None, secondary_text="", secondary=None) -> None:
        self.spinner.setVisible(loading)
        self._icon_name, self._icon_role = icon, icon_role
        self.icon.setVisible(bool(icon))
        self._refresh_icon()
        self.title.setText(title)
        self.title.setVisible(bool(title))
        self.text.setText(text)
        self.text.setVisible(bool(text))
        self._action = action
        self.button.setText(action_text)
        self.button.setVisible(bool(action_text and action))
        self._secondary_action = secondary
        self.secondary.setText(secondary_text)
        self.secondary.setVisible(bool(secondary_text and secondary))

    def show_loading(self, text: str = "") -> None:
        self._set(loading=True, text=text)

    def show_empty(self, icon: str, title: str, text: str = "", action_text: str = "", action=None,
                   secondary_text: str = "", secondary=None) -> None:
        self._set(icon=icon, title=title, text=text, action_text=action_text, action=action,
                  secondary_text=secondary_text, secondary=secondary)

    def show_error(self, text: str, action_text: str = "Try again", action=None, title: str = "Couldn't load this",
                   icon: str = "alert", secondary_text: str = "", secondary=None) -> None:
        self._set(icon=icon, icon_role="danger", title=title, text=text, action_text=action_text, action=action,
                  secondary_text=secondary_text, secondary=secondary)


class Banner(QFrame):
    def __init__(self, text: str = "", kind: str = "warning", icon: str = "alert", parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("Banner")
        self.setProperty("kind", kind)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 8, 8, 8)
        layout.setSpacing(10)
        self._icon_name = icon
        self._kind = kind
        self.icon = QLabel()
        layout.addWidget(self.icon)
        self.text = label(text, wrap=True)
        layout.addWidget(self.text, 1)
        self.action = Button("", "outline", size="sm")
        self.action.hide()
        layout.addWidget(self.action)
        self.close_btn = IconButton("close", "Dismiss", 28, 16)
        self.close_btn.clicked.connect(self.hide)
        layout.addWidget(self.close_btn)
        self._callback: Callable[[], None] | None = None
        self.action.clicked.connect(lambda: self._callback and self._callback())
        theme().changed.connect(self._refresh)
        self._refresh()

    def _refresh(self) -> None:
        role = {"warning": "warning", "error": "danger", "info": "accent_fg"}.get(self._kind, "warning")
        self.icon.setPixmap(theme().pixmap(self._icon_name, role, 20))

    def configure(self, text: str, kind: str = "warning", icon: str = "alert", action_text: str = "",
                  action: Callable[[], None] | None = None, closable: bool = True) -> None:
        self.text.setText(text)
        self._kind = kind
        self._icon_name = icon
        self.setProperty("kind", kind)
        repolish(self)
        self._refresh()
        self._callback = action
        self.action.setText(action_text)
        self.action.setVisible(bool(action_text and action))
        self.close_btn.setVisible(closable)


# ---------------------------------------------------------------------------- popover
class Popover(QFrame):
    """Floating panel that closes when clicking elsewhere."""

    closed = Signal()

    def __init__(self, parent: QWidget | None = None, width: int | None = None):
        super().__init__(parent, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 10, 12, 14)
        self.panel = QFrame()
        self.panel.setObjectName("Popover")
        if width:
            self.panel.setFixedWidth(width)
        shadow = QGraphicsDropShadowEffect(self.panel)
        shadow.setBlurRadius(30)
        shadow.setOffset(0, 8)
        shadow.setColor(QColor(0, 0, 0, 110))
        self.panel.setGraphicsEffect(shadow)
        outer.addWidget(self.panel)
        self.body = QVBoxLayout(self.panel)
        self.body.setContentsMargins(14, 12, 14, 12)
        self.body.setSpacing(8)

    def show_at(self, anchor: QWidget, align: str = "bottom-left", offset: int = 6) -> None:
        self.adjustSize()
        size = self.sizeHint()
        top_left = anchor.mapToGlobal(QPoint(0, 0))
        a = QRect(top_left, anchor.size())
        margin_l, margin_t = 12, 10
        if align.startswith("top"):
            y = a.top() - size.height() - offset + 14
        else:
            y = a.bottom() + offset - margin_t
        if align.endswith("right"):
            x = a.right() - size.width() + margin_l
        elif align.endswith("center"):
            x = a.center().x() - size.width() // 2
        else:
            x = a.left() - margin_l
        screen = anchor.screen().availableGeometry() if anchor.screen() else None
        if screen is not None:
            x = max(screen.left(), min(x, screen.right() - size.width()))
            if y + size.height() > screen.bottom():
                y = a.top() - size.height() - offset + 14
            y = max(screen.top(), y)
        self.move(x, y)
        self.show()

    def hideEvent(self, event) -> None:
        self.closed.emit()
        super().hideEvent(event)


def section_label(text: str) -> QLabel:
    lbl = label(text.upper(), "caps")
    f = lbl.font()
    f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.2)
    lbl.setFont(f)
    return lbl


def make_shadow(widget: QWidget, blur: int = 24, alpha: int = 90, dy: int = 6) -> None:
    effect = QGraphicsDropShadowEffect(widget)
    effect.setBlurRadius(blur)
    effect.setOffset(0, dy)
    effect.setColor(QColor(0, 0, 0, alpha))
    widget.setGraphicsEffect(effect)


def process_events() -> None:
    QApplication.processEvents()
