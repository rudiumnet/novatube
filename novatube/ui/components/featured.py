"""Home-page hero carousel and category tiles."""
from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QRectF, QSize, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from novatube.services.youtube import parsing
from novatube.services.youtube.models import Video
from novatube.ui.components.common import Button, ClampLabel, IconButton, draw_cover
from novatube.ui.themes import fonts, icons
from novatube.ui.themes.theme_manager import theme


class FeaturedCarousel(QWidget):
    watch = Signal(object)
    info = Signal(object)

    def __init__(self, ctx, parent: QWidget | None = None):
        super().__init__(parent)
        self.ctx = ctx
        self.slides: list[Video] = []
        self.index = 0
        self._pixmaps: dict[str, QPixmap] = {}
        self._previous: QPixmap | None = None
        self._fade = 1.0
        self._hover = False
        sp = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        sp.setHeightForWidth(True)
        self.setSizePolicy(sp)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(84, 30, 84, 46)
        text = QVBoxLayout()
        text.setSpacing(8)
        self.kicker = QLabel()
        self.kicker.setFont(fonts.display_font(16, QFont.Weight.Bold, True))
        f = self.kicker.font()
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 2.2)
        self.kicker.setFont(f)
        self.kicker.setStyleSheet("color: #FF3B45; background: transparent;")
        text.addWidget(self.kicker)
        self.title = ClampLabel("", 2, fonts.display_font(46, QFont.Weight.ExtraBold, True), role="on_accent")
        text.addWidget(self.title)
        self.desc = ClampLabel("", 2, fonts.ui_font(17, QFont.Weight.Medium), role="on_accent")
        text.addWidget(self.desc)
        text.addSpacing(10)
        buttons = QHBoxLayout()
        buttons.setSpacing(12)
        self.watch_btn = Button("Watch Now", "primary", "play", size="lg")
        self.watch_btn.clicked.connect(lambda: self.slides and self.watch.emit(self.slides[self.index]))
        self.info_btn = Button("More Info", "outline", "info", size="lg", icon_color="#FFFFFF")
        self.info_btn.setStyleSheet("QPushButton { color: white; border-color: rgba(255,255,255,0.55); background: rgba(10,10,14,0.35); }"
                                    "QPushButton:hover { background: rgba(255,255,255,0.12); }")
        self.info_btn.clicked.connect(lambda: self.slides and self.info.emit(self.slides[self.index]))
        buttons.addWidget(self.watch_btn)
        buttons.addWidget(self.info_btn)
        buttons.addStretch(1)
        text.addLayout(buttons)
        text.addStretch(1)
        holder = QWidget()
        holder.setLayout(text)
        holder.setMaximumWidth(640)
        holder.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        layout.addWidget(holder, 3)
        layout.addStretch(2)

        self.prev_btn = IconButton("chevron-left", "Previous", 46, 24, role="on_accent", hover_role="on_accent", circle=True, parent=self)
        self.next_btn = IconButton("chevron-right", "Next", 46, 24, role="on_accent", hover_role="on_accent", circle=True, parent=self)
        for b in (self.prev_btn, self.next_btn):
            b.setStyleSheet("QToolButton { background: rgba(10,10,14,0.55); border-radius: 23px; }"
                            "QToolButton:hover { background: rgba(255,32,43,0.85); }")
        self.prev_btn.clicked.connect(lambda: self.go(self.index - 1))
        self.next_btn.clicked.connect(lambda: self.go(self.index + 1))

        self._anim = QVariantAnimation(self, duration=450, easingCurve=QEasingCurve.Type.InOutCubic)
        self._anim.valueChanged.connect(self._set_fade)
        self._timer = QTimer(self, interval=9000)
        self._timer.timeout.connect(lambda: self.go(self.index + 1))
        theme().changed.connect(self.update)

    # ------------------------------------------------------------------ content
    def set_slides(self, videos: list[Video]) -> None:
        self.slides = videos[:6]
        self.index = 0
        self._previous = None
        for video in self.slides:
            if video.id not in self._pixmaps:
                self.ctx.images.load(video.thumbnail(1280), lambda pm, vid=video.id: self._loaded(vid, pm),
                                     owner=self, max_side=1600)
        self._show_text()
        multi = len(self.slides) > 1
        self.prev_btn.setVisible(multi)
        self.next_btn.setVisible(multi)
        if multi:
            self._timer.start()
        self.update()

    def _loaded(self, video_id: str, pixmap: QPixmap) -> None:
        self._pixmaps[video_id] = pixmap
        self.update()

    def _show_text(self) -> None:
        if not self.slides:
            return
        video = self.slides[self.index]
        kicker = {
            "trending": f"TRENDING NOW  ·  #{self.index + 1} IN {self.ctx.youtube.region}",
            "subscriptions": "NEW FROM YOUR CHANNELS",
            "history": "FROM CHANNELS YOU WATCH",
            "interests": "PICKED FOR YOUR INTERESTS",
        }.get(video.source, "FEATURED")
        self.kicker.setText(kicker)
        self.title.setText(video.title)
        meta = " • ".join(x for x in (video.channel_title, parsing.format_views(video.view_count),
                                      parsing.relative_time(video.published_at)) if x)
        first = (video.description or "").strip().split("\n")[0]
        self.desc.setText(meta + (f"\n{first}" if first else ""))

    def go(self, index: int) -> None:
        if not self.slides:
            return
        index %= len(self.slides)
        if index == self.index:
            return
        self._previous = self._pixmaps.get(self.slides[self.index].id)
        self.index = index
        self._show_text()
        self._anim.stop()
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.start()
        if self._timer.isActive():
            self._timer.start()

    def _set_fade(self, value) -> None:
        self._fade = float(value)
        self.update()

    # ------------------------------------------------------------------ geometry
    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return int(max(300, min(380, width * 0.25)))

    def sizeHint(self) -> QSize:
        return QSize(1200, 320)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        y = self.height() // 2 - 23
        self.prev_btn.move(18, y)
        self.next_btn.move(self.width() - 64, y)

    def enterEvent(self, event) -> None:
        self._timer.stop()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        if len(self.slides) > 1:
            self._timer.start()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        # dots
        if event.button() == Qt.MouseButton.LeftButton:
            for i, rect in enumerate(self._dot_rects()):
                if rect.adjusted(-4, -6, 4, 6).contains(event.position()):
                    self.go(i)
                    return
        super().mouseReleaseEvent(event)

    def _dot_rects(self) -> list[QRectF]:
        n = len(self.slides)
        widths = [26 if i == self.index else 8 for i in range(n)]
        total = sum(widths) + 8 * (n - 1)
        x = self.width() / 2 - total / 2
        rects = []
        for w in widths:
            rects.append(QRectF(x, self.height() - 22, w, 8))
            x += w + 8
        return rects

    # ------------------------------------------------------------------ painting
    def paintEvent(self, _event) -> None:
        t = theme()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(rect, 20, 20)
        p.save()
        p.setClipPath(path)
        p.fillRect(rect, QColor("#14151A"))
        current = self._pixmaps.get(self.slides[self.index].id) if self.slides else None
        if self._previous is not None and self._fade < 1.0:
            draw_cover(p, rect, self._previous)
            p.setOpacity(self._fade)
        if current is not None:
            draw_cover(p, rect, current)
        else:
            glow = QRadialGradient(rect.right() - rect.width() * 0.25, rect.center().y(), rect.width() * 0.5)
            glow.setColorAt(0, t.accent(0.35, scaled=False))
            glow.setColorAt(1, QColor(0, 0, 0, 0))
            p.fillRect(rect, glow)
            logo = icons.logo_pixmap(int(rect.height() * 0.6), 2.0)
            p.setOpacity(0.25)
            p.drawPixmap(int(rect.right() - rect.width() * 0.25 - rect.height() * 0.3), int(rect.center().y() - rect.height() * 0.3), logo)
        p.setOpacity(1.0)
        shade = QLinearGradient(rect.topLeft(), rect.topRight())
        shade.setColorAt(0.0, QColor(8, 8, 11, 242))
        shade.setColorAt(0.38, QColor(8, 8, 11, 190))
        shade.setColorAt(0.7, QColor(8, 8, 11, 40))
        shade.setColorAt(1.0, QColor(8, 8, 11, 10))
        p.fillRect(rect, shade)
        bottom = QLinearGradient(rect.bottomLeft(), QRectF(rect).topLeft())
        bottom.setColorAt(0.0, QColor(8, 8, 11, 170))
        bottom.setColorAt(0.35, QColor(8, 8, 11, 0))
        p.fillRect(rect, bottom)
        p.restore()
        p.setPen(QPen(t.accent(0.6), 1.3))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(rect, 20, 20)
        for i, dot in enumerate(self._dot_rects()):
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(t.palette.accent) if i == self.index else QColor(255, 255, 255, 150))
            p.drawRoundedRect(dot, 4, 4)


class CategoryCard(QAbstractButton):
    def __init__(self, icon_name: str, text: str, tinted: bool, parent: QWidget | None = None):
        super().__init__(parent)
        self.icon_name = icon_name
        self.setText(text)
        self.tinted = tinted
        self._hover = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumWidth(112)
        self.setFixedHeight(106)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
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
        t = theme()
        pal = t.palette
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if self.tinted:
            grad = QLinearGradient(r.topLeft(), r.bottomRight())
            base = QColor(pal.card)
            tint = t.accent(0.26 if pal.dark else 0.12)
            grad.setColorAt(0, _mix(base, tint))
            grad.setColorAt(1, base)
            p.setBrush(grad)
            border = t.accent(0.85 if self._hover else 0.45)
        else:
            p.setBrush(QColor(pal.card_hover if self._hover else pal.card))
            border = t.accent(0.8) if self._hover else QColor(pal.border_strong)
        p.setPen(QPen(border, 1.3))
        p.drawRoundedRect(r, 16, 16)
        icon_color = pal.accent_fg if self.tinted else pal.text
        size = 38
        p.drawPixmap(int(r.center().x() - size / 2), int(r.top() + 18), icons.pixmap(self.icon_name, icon_color, size, 2.0, 1.9))
        p.setFont(fonts.ui_font(17, QFont.Weight.DemiBold))
        p.setPen(QColor(pal.text))
        p.drawText(QRectF(r.left() + 4, r.bottom() - 40, r.width() - 8, 30), Qt.AlignmentFlag.AlignCenter, self.text())


def _mix(base: QColor, overlay: QColor) -> QColor:
    a = overlay.alphaF()
    return QColor(
        int(base.red() * (1 - a) + overlay.red() * a),
        int(base.green() * (1 - a) + overlay.green() * a),
        int(base.blue() * (1 - a) + overlay.blue() * a),
    )
