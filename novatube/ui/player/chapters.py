"""Chapter strip: horizontally scrollable chapter cards that seek the player."""
from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from novatube.services.youtube import parsing
from novatube.services.youtube.models import Chapter, Video
from novatube.ui.components.common import draw_cover
from novatube.ui.components.grid import Shelf
from novatube.ui.themes import fonts
from novatube.ui.themes.theme_manager import theme


def chapter_frame_url(video: Video, chapter: Chapter) -> str:
    """Closest YouTube auto-generated still for a chapter.

    The Data API doesn't expose frames at arbitrary times. YouTube does publish three
    auto-generated stills per video (hq1/hq2/hq3 ≈ 25/50/75% of the runtime); NovaTube uses the
    nearest one and falls back to the main thumbnail.
    """
    if not video.duration:
        return video.thumbnail(480)
    mid = ((chapter.start + (chapter.end or video.duration)) / 2) / video.duration
    if mid < 0.125:
        return video.thumbnail(480)
    index = 1 if mid < 0.375 else (2 if mid < 0.625 else 3)
    return f"https://i.ytimg.com/vi/{video.id}/hq{index}.jpg"


class ChapterCard(QWidget):
    clicked = Signal(float)

    def __init__(self, ctx, video: Video, chapter: Chapter, parent: QWidget | None = None):
        super().__init__(parent)
        self.ctx = ctx
        self.chapter = chapter
        self.active = False
        self._hover = False
        self._pixmap: QPixmap | None = None
        self.setFixedSize(186, 104)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(f"{parsing.format_duration(chapter.start)} · {chapter.title}")
        url = chapter_frame_url(video, chapter)
        fallback = video.thumbnail(480)
        ctx.images.load(url, self._loaded, owner=self, max_side=480,
                        on_error=lambda: url != fallback and ctx.images.load(fallback, self._loaded, owner=self, max_side=480))
        theme().changed.connect(self.update)

    def _loaded(self, pixmap: QPixmap) -> None:
        self._pixmap = pixmap
        self.update()

    def set_active(self, active: bool) -> None:
        if active != self.active:
            self.active = active
            self.update()

    def sizeHint(self) -> QSize:
        return QSize(186, 104)

    def enterEvent(self, event) -> None:
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.chapter.start)

    def paintEvent(self, _event) -> None:
        t = theme()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        r = QRectF(self.rect()).adjusted(1.5, 1.5, -1.5, -1.5)
        path = QPainterPath()
        path.addRoundedRect(r, 12, 12)
        p.save()
        p.setClipPath(path)
        if self._pixmap is not None:
            draw_cover(p, r, self._pixmap)
        else:
            p.fillRect(r, QColor(t.palette.card_hover))
        shade = QLinearGradient(r.topLeft(), r.bottomLeft())
        shade.setColorAt(0.25, QColor(0, 0, 0, 0))
        shade.setColorAt(1.0, QColor(0, 0, 0, 215))
        p.fillRect(r, shade)
        p.restore()
        p.setPen(QColor("#FFFFFF"))
        p.setFont(fonts.ui_font(15, QFont.Weight.Bold))
        p.drawText(QRectF(r.left() + 12, r.bottom() - 46, r.width() - 20, 20), Qt.AlignmentFlag.AlignLeft,
                   parsing.format_duration(self.chapter.start))
        f = fonts.ui_font(15, QFont.Weight.DemiBold)
        p.setFont(f)
        title = QFontMetrics(f).elidedText(self.chapter.title, Qt.TextElideMode.ElideRight, int(r.width() - 22))
        p.drawText(QRectF(r.left() + 12, r.bottom() - 26, r.width() - 20, 22), Qt.AlignmentFlag.AlignLeft, title)
        if self.active or self._hover:
            p.setPen(QPen(t.accent(1.0 if self.active else 0.7, scaled=False), 2.4 if self.active else 1.6))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r, 12, 12)
        if self.active:
            for i in range(1, 4):
                p.setPen(QPen(t.accent(0.14 / i), 2 + i * 2))
                p.drawRoundedRect(r.adjusted(-i, -i, i, i), 12 + i, 12 + i)


class ChapterStrip(QWidget):
    seek_requested = Signal(float)

    def __init__(self, ctx, parent: QWidget | None = None):
        super().__init__(parent)
        self.ctx = ctx
        self.cards: list[ChapterCard] = []
        self.chapters: list[Chapter] = []
        self._active = -1
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        header = QHBoxLayout()
        header.setSpacing(10)
        self.icon = QLabel()
        header.addWidget(self.icon)
        self.title = QLabel("Chapters")
        self.title.setFont(fonts.ui_font(19, QFont.Weight.Bold))
        header.addWidget(self.title)
        self.count = QLabel("")
        self.count.setProperty("role", "secondary")
        self.count.setFont(fonts.ui_font(17, QFont.Weight.Medium))
        header.addWidget(self.count)
        header.addStretch(1)
        layout.addLayout(header)
        self.shelf = Shelf(spacing=14)
        layout.addWidget(self.shelf)
        theme().changed.connect(lambda: self.icon.setPixmap(theme().pixmap("queue", "accent_fg", 22)))
        self.icon.setPixmap(theme().pixmap("queue", "accent_fg", 22))
        self.hide()

    def set_chapters(self, video: Video, chapters: list[Chapter]) -> None:
        self.shelf.clear()
        self.cards = []
        self.chapters = chapters
        self._active = -1
        if not chapters:
            self.hide()
            return
        self.count.setText(str(len(chapters)))
        for chapter in chapters:
            card = ChapterCard(self.ctx, video, chapter)
            card.clicked.connect(self.seek_requested)
            self.shelf.add(card)
            self.cards.append(card)
        self.show()

    def update_position(self, position: float) -> None:
        index = parsing.chapter_at(self.chapters, position)
        if index == self._active:
            return
        self._active = index
        for i, card in enumerate(self.cards):
            card.set_active(i == index)
        if 0 <= index < len(self.cards):
            self.shelf.ensure_visible(self.cards[index])
