"""Watch page sidebar: Watch Next, Queue and Related tabs, plus the autoplay countdown."""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractButton, QButtonGroup, QFrame, QHBoxLayout, QScrollArea, QStackedWidget, QVBoxLayout, QWidget,
)

from novatube.services.youtube.models import Video
from novatube.ui.components.cards import VideoRow
from novatube.ui.components.common import Button, ClampLabel, IconButton, StateView, label
from novatube.ui.components.thumbnail import Thumbnail
from novatube.ui.themes import fonts, icons
from novatube.ui.themes.theme_manager import theme


class TabButton(QAbstractButton):
    def __init__(self, text: str, icon_name: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.setText(text)
        self.icon_name = icon_name
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(44)
        self._hover = False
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
        if self.isChecked():
            grad = QLinearGradient(r.topLeft(), r.topRight())
            grad.setColorAt(0, QColor("#FF2F39"))
            grad.setColorAt(1, QColor("#B90E17"))
            p.setBrush(grad)
            p.setPen(QPen(QColor(255, 120, 126, 150), 1))
            p.drawRoundedRect(r, 12, 12)
            color = pal.on_accent
        else:
            if self._hover:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(pal.card_hover))
                p.drawRoundedRect(r, 12, 12)
            color = pal.text if self._hover else pal.text_secondary
        f = fonts.ui_font(15, QFont.Weight.DemiBold)
        p.setFont(f)
        text_w = p.fontMetrics().horizontalAdvance(self.text())
        total = 20 + 8 + text_w
        x = r.center().x() - total / 2
        p.drawPixmap(int(x), int(r.center().y() - 10), icons.pixmap(self.icon_name, color, 20, 2.0))
        p.setPen(QColor(color))
        p.drawText(QRectF(x + 28, r.top(), text_w + 4, r.height()), Qt.AlignmentFlag.AlignVCenter, self.text())


class UpNextCard(QFrame):
    """Autoplay countdown shown when a video ends."""

    play_now = Signal()
    cancelled = Signal()

    def __init__(self, ctx, parent: QWidget | None = None):
        super().__init__(parent)
        self.ctx = ctx
        self.setProperty("card", True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(12)
        self.thumb = Thumbnail(ctx, 10)
        self.thumb.setFixedSize(150, 84)
        self.thumb.clicked.connect(self.play_now)
        layout.addWidget(self.thumb)
        text = QVBoxLayout()
        text.setSpacing(4)
        self.kicker = label("", "accent")
        text.addWidget(self.kicker)
        self.title = ClampLabel("", 2, fonts.ui_font(14, QFont.Weight.DemiBold))
        text.addWidget(self.title)
        row = QHBoxLayout()
        play = Button("Play now", "primary", "play", size="sm")
        play.clicked.connect(self.play_now)
        cancel = Button("Cancel", "ghost", size="sm")
        cancel.clicked.connect(self.cancelled)
        row.addWidget(play)
        row.addWidget(cancel)
        row.addStretch(1)
        text.addLayout(row)
        layout.addLayout(text, 1)
        self.hide()

    def show_for(self, video: Video, seconds: int) -> None:
        self.thumb.set_video(video, None, 150)
        self.title.setText(video.title)
        self.set_remaining(seconds)
        self.show()

    def set_remaining(self, seconds: int) -> None:
        self.kicker.setText(f"Up next in {seconds}" if seconds > 0 else "Up next")


class VideoList(QScrollArea):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setProperty("transparent", True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        holder = QWidget()
        self.layout_ = QVBoxLayout(holder)
        self.layout_.setContentsMargins(0, 4, 4, 4)
        self.layout_.setSpacing(4)
        self.state = StateView(min_height=200)
        self.layout_.addWidget(self.state)
        self.layout_.addStretch(1)
        self.setWidget(holder)
        self.rows: list[VideoRow] = []

    def clear(self) -> None:
        for row in self.rows:
            row.hide()
            row.deleteLater()
        self.rows = []

    def add(self, row: VideoRow) -> None:
        self.layout_.insertWidget(self.layout_.count() - 1, row)
        self.rows.append(row)

    def add_widget(self, widget: QWidget) -> None:
        self.layout_.insertWidget(self.layout_.count() - 1, widget)


class SidePanel(QFrame):
    play = Signal(object)            # Video (not from queue)
    play_queued = Signal(object)     # Video from the queue
    related_requested = Signal()

    def __init__(self, ctx, parent: QWidget | None = None):
        super().__init__(parent)
        self.ctx = ctx
        self.setProperty("panel", True)
        self.current_id = ""
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 8, 12)
        root.setSpacing(10)
        tabs = QHBoxLayout()
        tabs.setSpacing(6)
        self.group = QButtonGroup(self)
        self.tab_next = TabButton("Watch Next", "play")
        self.tab_queue = TabButton("Queue", "queue")
        self.tab_related = TabButton("Related", "grid")
        for i, tab in enumerate((self.tab_next, self.tab_queue, self.tab_related)):
            self.group.addButton(tab, i)
            tabs.addWidget(tab)
        self.tab_next.setChecked(True)
        root.addLayout(tabs)
        self.up_next = UpNextCard(ctx)
        root.addWidget(self.up_next)
        self.stack = QStackedWidget()
        self.next_list = VideoList()
        self.queue_list = VideoList()
        self.related_list = VideoList()
        for w in (self.next_list, self.queue_list, self.related_list):
            self.stack.addWidget(w)
        root.addWidget(self.stack, 1)
        self.queue_tools = QHBoxLayout()
        self.queue_info = label("", "muted")
        self.queue_tools.addWidget(self.queue_info)
        self.queue_tools.addStretch(1)
        shuffle = IconButton("shuffle", "Shuffle upcoming", 32, 18)
        shuffle.clicked.connect(ctx.queue.shuffle_upcoming)
        clear_played = IconButton("history", "Remove played videos", 32, 18)
        clear_played.clicked.connect(ctx.queue.clear_played)
        clear = IconButton("trash", "Clear queue", 32, 18)
        clear.clicked.connect(self._clear_queue)
        for b in (shuffle, clear_played, clear):
            self.queue_tools.addWidget(b)
        self.queue_bar = QWidget()
        self.queue_bar.setLayout(self.queue_tools)
        root.addWidget(self.queue_bar)
        self.related_note = label("Related videos come from a YouTube search for this video's topic "
                                  "(100 API units, cached for a day).", "muted", wrap=True)
        root.addWidget(self.related_note)
        self.group.idClicked.connect(self._tab_changed)
        ctx.queue.changed.connect(self.refresh_queue)
        self._related_loaded_for = ""
        self._tab_changed(0)
        self.refresh_queue()

    # ------------------------------------------------------------------ tabs
    def _tab_changed(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        self.queue_bar.setVisible(index == 1)
        self.related_note.setVisible(index == 2)
        if index == 2 and self._related_loaded_for != self.current_id:
            self.related_requested.emit()

    def show_tab(self, index: int) -> None:
        self.group.button(index).setChecked(True)
        self._tab_changed(index)

    # ------------------------------------------------------------------ watch next
    def set_loading(self) -> None:
        self.next_list.clear()
        self.next_list.state.show_loading()
        self.next_list.state.show()
        self.related_list.clear()
        self.related_list.state.show_loading()
        self._related_loaded_for = ""

    def set_watch_next(self, videos: list[Video]) -> None:
        self.next_list.clear()
        if not videos:
            self.next_list.state.show_empty("discover", "Nothing queued up", "Add videos to the queue or explore Discover.")
            self.next_list.state.show()
            return
        self.next_list.state.hide()
        progress = self.ctx.library.progress_map([v.id for v in videos])
        for video in videos:
            row = VideoRow(self.ctx, video, 168, progress=progress.get(video.id), on_play=self.play.emit, title_px=14)
            self.next_list.add(row)

    def set_watch_next_error(self, text: str) -> None:
        self.next_list.clear()
        self.next_list.state.show_error(text, "", None, title="Couldn't load suggestions")
        self.next_list.state.show()

    # ------------------------------------------------------------------ queue
    def refresh_queue(self) -> None:
        q = self.ctx.queue
        self.tab_queue.setText(f"Queue ({len(q)})" if len(q) else "Queue")
        self.tab_queue.update()
        self.queue_list.clear()
        if not len(q):
            self.queue_list.state.show_empty("queue", "Your queue is empty",
                                             "Use “Add to queue” or “Play next” from any video's menu.")
            self.queue_list.state.show()
            self.queue_info.setText("")
            return
        self.queue_list.state.hide()
        upcoming = len(q.upcoming())
        self.queue_info.setText(f"{upcoming} up next" if q.index >= 0 else f"{len(q)} videos")
        for i, video in enumerate(q.items):
            row = VideoRow(self.ctx, video, 150, index=i + 1, removable=True, remove_tooltip="Remove from queue",
                           active=(i == q.index), on_play=self.play_queued.emit, title_px=14,
                           extra_menu=[("Move to top", "chevron-up", lambda v=video: q.move(v.id, 0)),
                                       ("Move to bottom", "chevron-down", lambda v=video: q.move(v.id, len(q) - 1)),
                                       ("Remove from queue", "close", lambda v=video: q.remove(v.id))])
            row.removed.connect(lambda v: q.remove(v.id))
            self.queue_list.add(row)

    def _clear_queue(self) -> None:
        items = self.ctx.queue.items
        self.ctx.queue.clear()
        self.ctx.toast("Queue cleared", action_text="Undo", action=lambda: self.ctx.queue.add_many(items))

    # ------------------------------------------------------------------ related
    def set_related(self, video_id: str, videos: list[Video]) -> None:
        self._related_loaded_for = video_id
        self.related_list.clear()
        if not videos:
            self.related_list.state.show_empty("grid", "No related videos found")
            self.related_list.state.show()
            return
        self.related_list.state.hide()
        for video in videos:
            self.related_list.add(VideoRow(self.ctx, video, 168, on_play=self.play.emit, title_px=14))

    def set_related_state(self, kind: str, text: str = "", action: Callable[[], None] | None = None) -> None:
        self.related_list.clear()
        if kind == "loading":
            self.related_list.state.show_loading()
        elif kind == "offer":
            self.related_list.state.show_empty("grid", "Load related videos", text, "Load related", action)
        else:
            self.related_list.state.show_error(text, "Try again", action, title="Couldn't load related videos")
        self.related_list.state.show()
