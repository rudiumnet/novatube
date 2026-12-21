"""Painted controls of the NovaTube player dock."""
from __future__ import annotations


from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF, QRadialGradient,
)
from PySide6.QtWidgets import QHBoxLayout, QSizePolicy, QSlider, QToolTip, QWidget

from novatube.services.youtube import parsing
from novatube.services.youtube.models import Chapter
from novatube.ui.components.common import IconButton
from novatube.ui.themes import fonts, icons
from novatube.ui.themes.theme_manager import theme


class ProgressBar(QWidget):
    """Seek bar with buffered range, chapter markers and hover preview."""

    seek_requested = Signal(float)
    scrubbing = Signal(float)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setFixedHeight(22)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.duration = 0.0
        self.position = 0.0
        self.buffered = 0.0
        self.chapters: list[Chapter] = []
        self._hover_x: float | None = None
        self._drag_value: float | None = None
        theme().changed.connect(self.update)

    def set_state(self, position: float, duration: float, buffered: float) -> None:
        self.position, self.duration, self.buffered = position, duration, buffered
        self.update()

    def set_chapters(self, chapters: list[Chapter]) -> None:
        self.chapters = chapters
        self.update()

    def _track(self) -> QRectF:
        return QRectF(8, self.height() / 2 - 2, self.width() - 16, 4)

    def _value_at(self, x: float) -> float:
        track = self._track()
        frac = (x - track.left()) / max(1.0, track.width())
        return max(0.0, min(1.0, frac)) * self.duration

    def _x_for(self, seconds: float) -> float:
        track = self._track()
        frac = seconds / self.duration if self.duration > 0 else 0.0
        return track.left() + max(0.0, min(1.0, frac)) * track.width()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.duration > 0:
            self._drag_value = self._value_at(event.position().x())
            self.scrubbing.emit(self._drag_value)
            self.update()

    def mouseMoveEvent(self, event) -> None:
        x = event.position().x()
        self._hover_x = x
        if self.duration > 0:
            value = self._value_at(x)
            if self._drag_value is not None:
                self._drag_value = value
                self.scrubbing.emit(value)
            text = parsing.format_duration(value)
            index = parsing.chapter_at(self.chapters, value)
            if index >= 0:
                text += f"  ·  {self.chapters[index].title}"
            anchor = event.globalPosition().toPoint()
            anchor.setY(self.mapToGlobal(self.rect().topLeft()).y() - 36)
            QToolTip.showText(anchor, text, self)
        self.update()

    def mouseReleaseEvent(self, event) -> None:
        if self._drag_value is not None:
            value = self._drag_value
            self._drag_value = None
            self.seek_requested.emit(value)
            self.update()

    def leaveEvent(self, event) -> None:
        self._hover_x = None
        QToolTip.hideText()
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, _event) -> None:
        t = theme()
        pal = t.palette
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        hover = self._hover_x is not None or self._drag_value is not None
        track = self._track()
        if hover:
            track.adjust(0, -1, 0, 1)
        radius = track.height() / 2
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(pal.border_strong))
        p.drawRoundedRect(track, radius, radius)
        if self.duration > 0:
            buffered = QRectF(track.left(), track.top(), track.width() * max(0.0, min(1.0, self.buffered)), track.height())
            p.setBrush(QColor(pal.text_muted))
            p.drawRoundedRect(buffered, radius, radius)
            shown = self._drag_value if self._drag_value is not None else self.position
            played_x = self._x_for(shown)
            grad = QLinearGradient(track.topLeft(), QPointF(played_x, track.top()))
            grad.setColorAt(0, QColor(pal.accent_pressed))
            grad.setColorAt(1, QColor(pal.accent_hover))
            p.setBrush(grad)
            p.drawRoundedRect(QRectF(track.left(), track.top(), played_x - track.left(), track.height()), radius, radius)
            if self._hover_x is not None and self._drag_value is None:
                p.setBrush(QColor(255, 255, 255, 50 if pal.dark else 70))
                hx = max(track.left(), min(self._hover_x, track.right()))
                if hx > played_x:
                    p.drawRect(QRectF(played_x, track.top(), hx - played_x, track.height()))
            for chapter in self.chapters[1:]:
                cx = self._x_for(chapter.start)
                size = 4.2 if hover else 3.4
                diamond = QPolygonF([QPointF(cx, track.center().y() - size), QPointF(cx + size, track.center().y()),
                                     QPointF(cx, track.center().y() + size), QPointF(cx - size, track.center().y())])
                p.setBrush(QColor("#FFFFFF") if pal.dark else QColor(pal.text))
                p.setPen(QPen(QColor(pal.surface), 1))
                p.drawPolygon(diamond)
            p.setPen(Qt.PenStyle.NoPen)
            glow = QRadialGradient(QPointF(played_x, track.center().y()), 12)
            glow.setColorAt(0, t.accent(0.55))
            glow.setColorAt(1, QColor(0, 0, 0, 0))
            p.setBrush(glow)
            p.drawEllipse(QPointF(played_x, track.center().y()), 12, 12)
            knob = 7.0 if hover else 6.0
            p.setBrush(QColor(pal.accent))
            p.setPen(QPen(QColor("#FFFFFF"), 1.6))
            p.drawEllipse(QPointF(played_x, track.center().y()), knob, knob)


class TransportCluster(QWidget):
    """Previous · Play/Pause · Next in one sculpted capsule; the centre key is NovaTube's hexagon button."""

    previous_clicked = Signal()
    play_clicked = Signal()
    next_clicked = Signal()

    def __init__(self, parent: QWidget | None = None, compact: bool = False):
        super().__init__(parent)
        self.compact = compact
        self.playing = False
        self.has_previous = True
        self.has_next = True
        self._hover: str | None = None
        self._pressed: str | None = None
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(QSize(170, 46) if compact else QSize(214, 58))
        self.setToolTip("")
        theme().changed.connect(self.update)

    def set_playing(self, playing: bool) -> None:
        self.playing = playing
        self.update()

    def set_navigation(self, has_previous: bool, has_next: bool) -> None:
        self.has_previous, self.has_next = has_previous, has_next
        self.update()

    def _part(self, x: float) -> str:
        third = self.width() * 0.3
        if x < third:
            return "prev"
        if x > self.width() - third:
            return "next"
        return "play"

    def mouseMoveEvent(self, event) -> None:
        part = self._part(event.position().x())
        if part != self._hover:
            self._hover = part
            self.setToolTip({"prev": "Previous (Shift+P)", "next": "Next (Shift+N)", "play": "Play / pause (Space)"}[part])
            self.update()

    def leaveEvent(self, event) -> None:
        self._hover = None
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._pressed = self._part(event.position().x())
            self.update()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton or self._pressed is None:
            return
        part = self._part(event.position().x())
        pressed, self._pressed = self._pressed, None
        self.update()
        if part != pressed:
            return
        if part == "prev" and self.has_previous:
            self.previous_clicked.emit()
        elif part == "next" and self.has_next:
            self.next_clicked.emit()
        elif part == "play":
            self.play_clicked.emit()

    def paintEvent(self, _event) -> None:
        t = theme()
        pal = t.palette
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        cy = h / 2
        cap_h = h * 0.74
        capsule = QPainterPath()
        inset = 4
        slant = cap_h * 0.32
        capsule.moveTo(inset + slant, cy - cap_h / 2)
        capsule.lineTo(w - inset - slant, cy - cap_h / 2)
        capsule.lineTo(w - inset, cy)
        capsule.lineTo(w - inset - slant, cy + cap_h / 2)
        capsule.lineTo(inset + slant, cy + cap_h / 2)
        capsule.lineTo(inset, cy)
        capsule.closeSubpath()
        bg = QLinearGradient(0, cy - cap_h / 2, 0, cy + cap_h / 2)
        bg.setColorAt(0, QColor(pal.card_hover))
        bg.setColorAt(1, QColor(pal.surface))
        p.setPen(QPen(t.accent(0.45), 1.2))
        p.setBrush(bg)
        p.drawPath(capsule)

        for part, cx, enabled in (("prev", w * 0.16, self.has_previous), ("next", w * 0.84, self.has_next)):
            if self._hover == part and enabled:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(pal.border_strong))
                p.drawEllipse(QPointF(cx, cy), cap_h * 0.42, cap_h * 0.42)
            color = pal.text if enabled else pal.text_muted
            size = 18 if self.compact else 22
            px = icons.pixmap("skip-prev" if part == "prev" else "skip-next", color, size, 2.0)
            p.drawPixmap(int(cx - size / 2), int(cy - size / 2), px)

        # centre hexagon
        hex_w = h * (1.18 if self.compact else 1.22)
        hex_h = h * 0.96
        if self._pressed == "play":
            hex_w *= 0.95
            hex_h *= 0.95
        cx = w / 2
        tip = hex_h * 0.30
        hexagon = QPainterPath()
        hexagon.moveTo(cx - hex_w / 2 + tip, cy - hex_h / 2)
        hexagon.lineTo(cx + hex_w / 2 - tip, cy - hex_h / 2)
        hexagon.lineTo(cx + hex_w / 2, cy)
        hexagon.lineTo(cx + hex_w / 2 - tip, cy + hex_h / 2)
        hexagon.lineTo(cx - hex_w / 2 + tip, cy + hex_h / 2)
        hexagon.lineTo(cx - hex_w / 2, cy)
        hexagon.closeSubpath()
        for i in range(3, 0, -1):  # soft halo
            p.setPen(QPen(t.accent(0.10 * i / 3), 2 + i * 3))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(hexagon)
        fill = QLinearGradient(cx, cy - hex_h / 2, cx, cy + hex_h / 2)
        top = QColor("#FF4D56") if self._hover == "play" else QColor("#FF3A44")
        fill.setColorAt(0, top)
        fill.setColorAt(1, QColor("#C70F19"))
        p.setPen(QPen(QColor(255, 140, 146, 210), 1.2))
        p.setBrush(fill)
        p.drawPath(hexagon)
        shine = QPainterPath()
        shine.moveTo(cx - hex_w / 2 + tip + 2, cy - hex_h / 2 + 2)
        shine.lineTo(cx + hex_w / 2 - tip - 2, cy - hex_h / 2 + 2)
        shine.lineTo(cx + hex_w / 2 - tip * 0.4, cy - hex_h * 0.18)
        shine.lineTo(cx - hex_w / 2 + tip * 0.4, cy - hex_h * 0.18)
        shine.closeSubpath()
        p.fillPath(shine, QColor(255, 255, 255, 34))
        size = 22 if self.compact else 28
        glyph = icons.pixmap("pause" if self.playing else "play", "#FFFFFF", size, 2.0)
        offset = 0 if self.playing else size * 0.06
        p.drawPixmap(int(cx - size / 2 + offset), int(cy - size / 2), glyph)


class Visualizer(QWidget):
    """Spectrum bars fed by the system-audio analyser (see services/playback/visualizer.py)."""

    def __init__(self, mirrored: bool = False, bars: int = 14, parent: QWidget | None = None):
        super().__init__(parent)
        self.mirrored = mirrored
        self.count = bars
        self.levels = [0.0] * bars
        self.active = False
        self.setMinimumWidth(40)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(40)
        self._decay = QTimer(self, interval=40)
        self._decay.timeout.connect(self._fade)
        theme().changed.connect(self.update)

    def set_active(self, active: bool) -> None:
        self.active = active
        if not active:
            self._decay.start()
        self.update()

    def set_levels(self, levels: list[float]) -> None:
        if not self.active or not levels:
            return
        n = self.count
        step = len(levels) / n
        values = [levels[min(len(levels) - 1, int(i * step))] for i in range(n)]
        if self.mirrored:
            values = list(reversed(values))
        self.levels = values
        self.update()

    def _fade(self) -> None:
        self.levels = [v * 0.8 for v in self.levels]
        if max(self.levels, default=0) < 0.01:
            self.levels = [0.0] * self.count
            self._decay.stop()
        self.update()

    def paintEvent(self, _event) -> None:
        if max(self.levels, default=0) <= 0.005:
            return
        t = theme()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        gap = 3.0
        bar_w = max(2.0, (w - gap * (self.count - 1)) / self.count)
        for i, level in enumerate(self.levels):
            bh = max(2.0, level * (h - 4))
            x = i * (bar_w + gap)
            r = QRectF(x, (h - bh) / 2, bar_w, bh)
            grad = QLinearGradient(r.topLeft(), r.bottomLeft())
            grad.setColorAt(0, t.accent(0.95, scaled=False))
            grad.setColorAt(0.5, QColor(t.palette.accent_hover))
            grad.setColorAt(1, t.accent(0.6, scaled=False))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(grad)
            p.drawRoundedRect(r, bar_w / 2, bar_w / 2)


class VolumeControl(QWidget):
    volume_changed = Signal(int)
    mute_toggled = Signal()

    def __init__(self, parent: QWidget | None = None, slider_width: int = 110):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self.button = IconButton("volume", "Mute (M)", 38, 22, role="text")
        self.button.clicked.connect(self.mute_toggled)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 100)
        self.slider.setFixedWidth(slider_width)
        self.slider.setCursor(Qt.CursorShape.PointingHandCursor)
        self.slider.valueChanged.connect(self._changed)
        layout.addWidget(self.button)
        layout.addWidget(self.slider)
        self._muted = False

    def _changed(self, value: int) -> None:
        self._update_icon(value, self._muted)
        self.volume_changed.emit(value)

    def set_state(self, volume: int, muted: bool) -> None:
        self._muted = muted
        self.slider.blockSignals(True)
        self.slider.setValue(volume)
        self.slider.blockSignals(False)
        self._update_icon(volume, muted)

    def _update_icon(self, volume: int, muted: bool) -> None:
        name = "volume-mute" if muted or volume == 0 else ("volume-low" if volume < 50 else "volume")
        self.button.set_icon_name(name)
        self.button.setToolTip(("Unmute" if muted else "Mute") + f" (M) · {volume}%")

    def wheelEvent(self, event) -> None:
        delta = 5 if event.angleDelta().y() > 0 else -5
        self.slider.setValue(max(0, min(100, self.slider.value() + delta)))
        event.accept()


class TimeLabel(QWidget):
    clicked = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.position = 0.0
        self.duration = 0.0
        self.remaining = False
        self.live = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Click to show remaining time")
        self._font = fonts.ui_font(15, QFont.Weight.DemiBold)
        self.setFixedHeight(30)
        theme().changed.connect(self.update)

    def set_time(self, position: float, duration: float) -> None:
        self.position, self.duration = position, duration
        text = self.text()
        w = QFontMetrics(self._font).horizontalAdvance(text) + 8
        if w > self.width():
            self.setFixedWidth(w)
        self.update()

    def text(self) -> str:
        if self.live:
            return "● LIVE"
        if self.remaining and self.duration:
            return f"-{parsing.format_duration(max(0, self.duration - self.position))} / {parsing.format_duration(self.duration)}"
        return f"{parsing.format_duration(self.position)} / {parsing.format_duration(self.duration)}"

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.remaining = not self.remaining
            self.update()
            self.clicked.emit()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        p.setFont(self._font)
        p.setPen(theme().color("accent_fg" if self.live else "text"))
        p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.text())
