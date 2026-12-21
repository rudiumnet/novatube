"""Painted thumbnail with rounded corners, badges, watch progress and a branded placeholder."""
from __future__ import annotations

import hashlib

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QSizePolicy, QWidget

from novatube.services.youtube import parsing
from novatube.services.youtube.models import Video
from novatube.ui.components.common import draw_cover
from novatube.ui.themes import fonts, icons
from novatube.ui.themes.theme_manager import theme


class Thumbnail(QWidget):
    clicked = Signal()

    def __init__(self, ctx, radius: int = 12, aspect: float = 16 / 9, parent: QWidget | None = None):
        super().__init__(parent)
        self.ctx = ctx
        self.radius = radius
        self.aspect = aspect
        self._url = ""
        self._pixmap: QPixmap | None = None
        self._scaled: QPixmap | None = None
        self._scaled_key: tuple = ()
        self._seed = ""
        self._duration = ""
        self._live = False
        self._upcoming = False
        self._short = False
        self._progress = 0.0
        self._hover = False
        self._selected = False
        self._overlay = ""
        self._overlay_icon = ""
        sp = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        sp.setHeightForWidth(True)
        self.setSizePolicy(sp)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        theme().changed.connect(self.update)

    # ------------------------------------------------------------------ content
    def set_video(self, video: Video, progress: float | None = None, width_hint: int = 360) -> None:
        self._seed = video.id
        self._live = video.is_live
        self._upcoming = video.is_upcoming
        self._short = video.short
        self._duration = "" if (video.is_live or video.is_upcoming or not video.duration) else parsing.format_duration(video.duration)
        self._progress = progress or 0.0
        self.set_url(video.thumbnail(int(width_hint * 1.6)))

    def set_url(self, url: str, seed: str = "", fallback: str = "") -> None:
        if seed:
            self._seed = seed
        if url == self._url and self._pixmap is not None:
            return
        self._url = url
        self._pixmap = None
        self._scaled = None
        self.update()
        if url:
            on_error = (lambda: self.set_url(fallback, seed)) if fallback and fallback != url else None
            self.ctx.images.load(url, self._loaded, owner=self, max_side=1280, on_error=on_error)

    def set_progress(self, progress: float) -> None:
        self._progress = max(0.0, min(1.0, progress))
        self.update()

    def set_overlay(self, text: str, icon_name: str = "playlists") -> None:
        self._overlay = text
        self._overlay_icon = icon_name
        self.update()

    def set_hover(self, hover: bool) -> None:
        if hover != self._hover:
            self._hover = hover
            self.update()

    def set_selected(self, selected: bool) -> None:
        self._selected = selected
        self.update()

    def _loaded(self, pixmap: QPixmap) -> None:
        self._pixmap = pixmap
        self._scaled = None
        self.update()

    # ------------------------------------------------------------------ sizing
    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return round(width / self.aspect)

    def sizeHint(self) -> QSize:
        return QSize(320, round(320 / self.aspect))

    # ------------------------------------------------------------------ events
    def enterEvent(self, event) -> None:
        self.set_hover(True)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self.set_hover(False)
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    # ------------------------------------------------------------------ painting
    def _cover_pixmap(self, rect: QRectF) -> QPixmap | None:
        if self._pixmap is None:
            return None
        dpr = self.devicePixelRatioF()
        key = (int(rect.width()), int(rect.height()), dpr, self._hover)
        if self._scaled is None or self._scaled_key != key:
            zoom = 1.04 if self._hover else 1.0
            target = QPixmap(int(rect.width() * dpr), int(rect.height() * dpr))
            target.fill(Qt.GlobalColor.transparent)
            p = QPainter(target)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            w, h = rect.width() * dpr, rect.height() * dpr
            draw_cover(p, QRectF(-(zoom - 1) * w / 2, -(zoom - 1) * h / 2, w * zoom, h * zoom), self._pixmap)
            p.end()
            target.setDevicePixelRatio(dpr)
            self._scaled = target
            self._scaled_key = key
        return self._scaled

    def paintEvent(self, _event) -> None:
        t = theme()
        pal = t.palette
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        rect = QRectF(self.rect())
        path = QPainterPath()
        path.addRoundedRect(rect, self.radius, self.radius)
        p.save()
        p.setClipPath(path)
        cover = self._cover_pixmap(rect)
        if cover is not None:
            p.drawPixmap(rect.topLeft(), cover)
        else:
            self._paint_placeholder(p, rect)
        if self._overlay:
            self._paint_overlay(p, rect)
        if self._progress > 0.01:
            bar = QRectF(rect.left(), rect.bottom() - 4, rect.width(), 4)
            p.fillRect(bar, QColor(255, 255, 255, 90))
            p.fillRect(QRectF(bar.left(), bar.top(), bar.width() * self._progress, 4), QColor(pal.accent))
        p.restore()

        f = fonts.ui_font(12, QFont.Weight.Bold)
        p.setFont(f)
        fm = QFontMetrics(f)
        bottom = rect.bottom() - (10 if self._progress > 0.01 else 7)
        if self._live or self._upcoming:
            text = "LIVE" if self._live else "UPCOMING"
            w = fm.horizontalAdvance(text) + (22 if self._live else 14)
            badge = QRectF(rect.right() - w - 7, bottom - 20, w, 20)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(pal.accent) if self._live else QColor(0, 0, 0, 200))
            p.drawRoundedRect(badge, 5, 5)
            if self._live:
                p.setBrush(QColor("#FFFFFF"))
                p.drawEllipse(QRectF(badge.left() + 7, badge.center().y() - 3, 6, 6))
            p.setPen(QColor("#FFFFFF"))
            p.drawText(badge.adjusted(14 if self._live else 0, 0, 0, 0), Qt.AlignmentFlag.AlignCenter, text)
        elif self._duration:
            w = fm.horizontalAdvance(self._duration) + 12
            badge = QRectF(rect.right() - w - 7, bottom - 20, w, 20)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(pal.badge_bg))
            p.drawRoundedRect(badge, 5, 5)
            p.setPen(QColor("#FFFFFF"))
            p.drawText(badge, Qt.AlignmentFlag.AlignCenter, self._duration)

        if self._hover or self._selected:
            pen = QPen(t.accent(0.95 if self._selected else 0.8, scaled=False), 2.0)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(rect.adjusted(1, 1, -1, -1), self.radius - 1, self.radius - 1)

    def _paint_placeholder(self, p: QPainter, rect: QRectF) -> None:
        pal = theme().palette
        digest = hashlib.md5((self._seed or "nova").encode()).digest()
        hue = digest[1] / 255 * 360
        tint = QColor.fromHsl(int(hue), 90 if pal.dark else 60, 40 if pal.dark else 215)
        base_a = QColor(pal.placeholder_a)
        grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
        grad.setColorAt(0, tint)
        grad.setColorAt(0.55, base_a)
        grad.setColorAt(1, QColor(pal.placeholder_b))
        p.fillRect(rect, grad)
        size = int(min(rect.width(), rect.height()) * 0.32)
        if size > 12:
            logo = icons.logo_pixmap(size, 2.0)
            p.setOpacity(0.22)
            p.drawPixmap(int(rect.center().x() - size / 2), int(rect.center().y() - size / 2), logo)
            p.setOpacity(1.0)

    def _paint_overlay(self, p: QPainter, rect: QRectF) -> None:
        panel = QRectF(rect.right() - rect.width() * 0.36, rect.top(), rect.width() * 0.36, rect.height())
        p.fillRect(panel, QColor(10, 10, 14, 200))
        f = fonts.ui_font(14, QFont.Weight.Bold)
        p.setFont(f)
        p.setPen(QColor("#FFFFFF"))
        icon = icons.pixmap(self._overlay_icon, "#FFFFFF", 24, 2.0)
        cx = panel.center().x()
        p.drawPixmap(int(cx - 12), int(panel.center().y() - 26), icon)
        p.drawText(QRectF(panel.left(), panel.center().y() + 2, panel.width(), 22), Qt.AlignmentFlag.AlignCenter, self._overlay)
