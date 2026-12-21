"""'More info' dialog for a video (used by the featured carousel)."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QTextBrowser, QVBoxLayout, QWidget

from novatube.services.youtube import parsing
from novatube.services.youtube.models import Video
from novatube.ui.components.common import Button, label
from novatube.ui.components.thumbnail import Thumbnail
from novatube.ui.themes.theme_manager import theme


class VideoInfoDialog(QDialog):
    def __init__(self, ctx, video: Video, parent: QWidget | None = None):
        super().__init__(parent)
        self.ctx = ctx
        self.video = video
        self.setWindowTitle(video.title)
        self.setMinimumSize(720, 540)
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 18)
        root.setSpacing(12)
        top = QHBoxLayout()
        top.setSpacing(18)
        thumb = Thumbnail(ctx, 12)
        thumb.setFixedSize(320, 180)
        thumb.set_video(video, None, 320)
        thumb.clicked.connect(self._watch)
        top.addWidget(thumb)
        info = QVBoxLayout()
        title = label(video.title, "h2", wrap=True)
        info.addWidget(title)
        channel = Button(video.channel_title, "link")
        channel.clicked.connect(lambda: (self.accept(), ctx.open_channel(video.channel_id)))
        info.addWidget(channel, 0, Qt.AlignmentFlag.AlignLeft)
        facts = [
            parsing.format_views(video.view_count),
            f"{parsing.format_count(video.like_count)} likes" if video.like_count is not None else "",
            f"Published {parsing.format_date(video.published_at)}" if video.published_at else "",
            f"Duration {parsing.format_duration(video.duration)}" if video.duration else "",
        ]
        info.addWidget(label(" • ".join(f for f in facts if f), "secondary", wrap=True))
        info.addStretch(1)
        actions = QHBoxLayout()
        watch = Button("Watch Now", "primary", "play")
        watch.clicked.connect(self._watch)
        later = Button("Watch Later", "outline", "clock")
        later.clicked.connect(lambda: (ctx.library.toggle_watch_later(video), ctx.toast("Watch Later updated")))
        queue = Button("Add to queue", "outline", "queue-add")
        queue.clicked.connect(lambda: (ctx.queue.add(video), ctx.toast("Added to queue")))
        for b in (watch, later, queue):
            actions.addWidget(b)
        actions.addStretch(1)
        info.addLayout(actions)
        top.addLayout(info, 1)
        root.addLayout(top)
        desc = QTextBrowser()
        desc.setOpenLinks(False)
        desc.anchorClicked.connect(self._link)
        desc.setHtml(parsing.description_html(video.description or "No description.", theme().palette.accent_fg))
        root.addWidget(desc, 1)
        close = Button("Close", "ghost")
        close.clicked.connect(self.accept)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(close)
        root.addLayout(row)

    def _watch(self) -> None:
        self.accept()
        self.ctx.play(self.video)

    def _link(self, url) -> None:
        text = url.toString()
        if text.startswith("nova://seek/"):
            self.accept()
            self.ctx.play(self.video, start=float(text.rsplit("/", 1)[1]))
        elif text.startswith("nova://hashtag/"):
            self.accept()
            self.ctx.search("#" + text.rsplit("/", 1)[1])
        else:
            self.accept()
            self.ctx.open_url(text)
