"""Everything below the player: title, channel, engagement actions and the description."""
from __future__ import annotations

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QFont, QPainter, QPainterPath
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QMenu, QTextBrowser, QVBoxLayout, QWidget,
)

from novatube.services.youtube import parsing
from novatube.services.youtube.models import Channel, Video
from novatube.ui.components.common import Avatar, Button, IconButton, LinkLabel, label
from novatube.ui.components.menus import add_action
from novatube.ui.components.subscribe import JoinButton, SubscribeButton
from novatube.ui.themes import fonts
from novatube.ui.themes.theme_manager import theme


class TagChip(Button):
    def __init__(self, text: str, parent: QWidget | None = None):
        super().__init__(text, "chip", parent=parent)
        self.setToolTip(f"Search for “{text}”")


class LikeBar(QFrame):
    """Like / dislike pill. Ratings are YouTube account actions (videos.rate, 50 quota units)."""

    def __init__(self, ctx, parent: QWidget | None = None):
        super().__init__(parent)
        self.ctx = ctx
        self.video: Video | None = None
        self.rating = "none"
        self._busy = False
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.like = Button("", "outline", "thumbs-up", icon_size=20)
        self.like.setCheckable(True)
        self.like.setStyleSheet("QPushButton { border-top-right-radius: 0; border-bottom-right-radius: 0; padding-right: 14px; }")
        self.dislike = Button("", "outline", "thumbs-down", icon_size=20)
        self.dislike.setCheckable(True)
        self.dislike.setStyleSheet("QPushButton { border-top-left-radius: 0; border-bottom-left-radius: 0; border-left: none; padding-left: 12px; }")
        self.like.clicked.connect(lambda: self._rate("like"))
        self.dislike.clicked.connect(lambda: self._rate("dislike"))
        layout.addWidget(self.like)
        layout.addWidget(self.dislike)
        ctx.account.state_changed.connect(self._refresh_rating)

    def set_video(self, video: Video) -> None:
        self.video = video
        self.rating = "none"
        self._render()
        self._refresh_rating()

    def _render(self) -> None:
        count = self.video.like_count if self.video else None
        self.like.setText(parsing.format_count(count) if count is not None else "Like")
        self.like.setChecked(self.rating == "like")
        self.dislike.setChecked(self.rating == "dislike")
        self.like.set_icon_name("thumbs-up-fill" if self.rating == "like" else "thumbs-up")
        self.dislike.set_icon_name("thumbs-down-fill" if self.rating == "dislike" else "thumbs-down")
        account = "your YouTube account" if self.ctx.signed_in() else "your YouTube account (sign-in required)"
        self.like.setToolTip(f"I like this — rates the video on {account}")
        self.dislike.setToolTip(f"I dislike this — rates the video on {account}. YouTube no longer shows dislike counts.")

    def _refresh_rating(self) -> None:
        if not self.ctx.signed_in() or self.video is None:
            self._render()
            return
        video_id = self.video.id
        self.ctx.run(self.ctx.youtube.rating, video_id, owner=self,
                     on_done=lambda r: self._rating_loaded(video_id, r), on_error=lambda _e: None)

    def _rating_loaded(self, video_id: str, rating: str) -> None:
        if self.video is not None and self.video.id == video_id:
            self.rating = rating
            self._render()

    def _rate(self, which: str) -> None:
        self._render()  # undo the automatic checked toggle until confirmed
        if self.video is None or self._busy:
            return
        if not self.ctx.require_sign_in("Likes and dislikes are saved on your YouTube account."):
            return
        new = "none" if self.rating == which else which
        previous = self.rating
        video = self.video
        self._busy = True

        def done(_r) -> None:
            self._busy = False
            if video.like_count is not None:
                if previous == "like":
                    video.like_count -= 1
                if new == "like":
                    video.like_count += 1
            self.rating = new
            self._render()
            if new != "none":
                self.ctx.toast("Added to Liked videos" if new == "like" else "You disliked this video")

        def failed(exc) -> None:
            self._busy = False
            self.ctx.error_toast(exc, "Couldn't rate: ")

        self.ctx.run(self.ctx.youtube.rate, video.id, new, on_done=done, on_error=failed, owner=self)


class DescriptionPanel(QFrame):
    seek_requested = Signal(float)

    def __init__(self, ctx, parent: QWidget | None = None):
        super().__init__(parent)
        self.ctx = ctx
        self.setObjectName("Description")
        self.video: Video | None = None
        self.expanded = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 14, 18, 10)
        layout.setSpacing(6)
        self.browser = QTextBrowser()
        self.browser.setOpenLinks(False)
        self.browser.setFrameShape(QFrame.Shape.NoFrame)
        self.browser.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.browser.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.browser.anchorClicked.connect(self._link)
        self.browser.setFont(fonts.ui_font(15, QFont.Weight.Medium))
        layout.addWidget(self.browser)
        self.meta = QWidget()
        self.meta_grid = QGridLayout(self.meta)
        self.meta_grid.setContentsMargins(0, 6, 0, 4)
        self.meta_grid.setHorizontalSpacing(24)
        self.meta_grid.setVerticalSpacing(6)
        self.meta.hide()
        layout.addWidget(self.meta)
        self.toggle = Button("Show more", "link", "chevron-down")
        self.toggle.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.toggle.clicked.connect(self._toggle)
        layout.addWidget(self.toggle, 0, Qt.AlignmentFlag.AlignLeft)
        theme().changed.connect(self._render)

    def set_video(self, video: Video) -> None:
        self.video = video
        self.expanded = False
        self._render()

    def _render(self) -> None:
        if self.video is None:
            return
        text = self.video.description.strip() or "No description provided."
        self.browser.setHtml(
            f'<div style="color:{theme().palette.text}; line-height:135%;">'
            f'{parsing.description_html(text, theme().palette.accent_fg, self.video.id)}</div>')
        self._fill_meta()
        self.meta.setVisible(self.expanded)
        self.toggle.setText("Show less" if self.expanded else "Show more")
        self.toggle.set_icon_name("chevron-up" if self.expanded else "chevron-down")
        self._fit()

    def _fill_meta(self) -> None:
        while self.meta_grid.count():
            item = self.meta_grid.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
        v = self.video
        rows = [
            ("Published", parsing.format_date(v.published_at)),
            ("Views", f"{v.view_count:,}" if v.view_count is not None else "—"),
            ("Likes", f"{v.like_count:,}" if v.like_count is not None else "Hidden"),
            ("Comments", f"{v.comment_count:,}" if v.comment_count is not None else "—"),
            ("Duration", parsing.format_duration(v.duration) if v.duration else "—"),
            ("Definition", {"hd": "HD", "sd": "SD"}.get(v.definition, "—")),
            ("Captions", "Uploaded captions" if v.caption else "Auto-generated or none"),
            ("License", {"creativeCommon": "Creative Commons", "youtube": "Standard YouTube License"}.get(v.license, "—")),
        ]
        for i, (key, value) in enumerate(rows):
            k = label(key, "muted")
            val = label(value, "")
            self.meta_grid.addWidget(k, i // 2, (i % 2) * 2)
            self.meta_grid.addWidget(val, i // 2, (i % 2) * 2 + 1)
        if v.tags:
            tags = label("Tags: " + ", ".join(v.tags[:30]), "secondary", wrap=True)
            self.meta_grid.addWidget(tags, len(rows) // 2 + 1, 0, 1, 4)

    def _toggle(self) -> None:
        self.expanded = not self.expanded
        self._render()

    def _fit(self) -> None:
        doc = self.browser.document()
        doc.setTextWidth(max(200, self.browser.viewport().width()))
        full = int(doc.size().height()) + 6
        line = self.browser.fontMetrics().lineSpacing()
        collapsed = int(line * 2.8) + 8
        self.browser.setFixedHeight(full if self.expanded else min(full, collapsed))
        self.toggle.setVisible(self.expanded or full > collapsed + 4 or bool(self.video and self.video.tags))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit()

    def _link(self, url) -> None:
        text = url.toString()
        if text.startswith("nova://seek/"):
            self.seek_requested.emit(float(text.rsplit("/", 1)[1]))
        elif text.startswith("nova://hashtag/"):
            self.ctx.search("#" + text.rsplit("/", 1)[1])
        else:
            self.ctx.open_url(text)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        path.moveTo(14, 12)
        path.lineTo(19, 12)
        path.lineTo(11, self.height() - 12)
        path.lineTo(6, self.height() - 12)
        path.closeSubpath()
        p.fillPath(path, theme().accent(0.9, scaled=False))


class WatchInfo(QWidget):
    """Title block, channel row with subscribe/join and the engagement actions."""

    seek_requested = Signal(float)
    mini_requested = Signal()

    def __init__(self, ctx, parent: QWidget | None = None):
        super().__init__(parent)
        self.ctx = ctx
        self.video: Video | None = None
        self.channel = Channel(id="")
        self.position_provider = lambda: 0.0
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 0, 18, 0)
        root.setSpacing(12)
        self.title = QLabel()
        self.title.setWordWrap(True)
        self.title.setFont(fonts.ui_font(26, QFont.Weight.Bold))
        self.title.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        root.addWidget(self.title)
        meta = QHBoxLayout()
        meta.setSpacing(8)
        self.meta = label("", "secondary")
        self.meta.setFont(fonts.ui_font(15, QFont.Weight.Medium))
        meta.addWidget(self.meta)
        meta.addSpacing(10)
        self.tags = QHBoxLayout()
        self.tags.setSpacing(6)
        meta.addLayout(self.tags)
        meta.addStretch(1)
        root.addLayout(meta)

        row = QHBoxLayout()
        row.setSpacing(12)
        self.avatar = Avatar(ctx, 52)
        self.avatar.clicked.connect(self._open_channel)
        row.addWidget(self.avatar)
        names = QVBoxLayout()
        names.setSpacing(0)
        self.channel_name = LinkLabel("", "")
        self.channel_name.setFont(fonts.ui_font(18, QFont.Weight.Bold))
        self.channel_name.clicked.connect(self._open_channel)
        names.addWidget(self.channel_name)
        self.subs = label("", "secondary")
        names.addWidget(self.subs)
        row.addLayout(names)
        row.addSpacing(10)
        self.subscribe = SubscribeButton(ctx, self.channel)
        row.addWidget(self.subscribe)
        self.join = JoinButton(ctx, self.channel)
        row.addWidget(self.join)
        row.addStretch(1)
        self.likes = LikeBar(ctx)
        row.addWidget(self.likes)
        self.share = IconButton("share", "Share", 44, 22, role="text", circle=True)
        self.share.clicked.connect(self._share_menu)
        self.save = IconButton("save", "Save to playlist (NovaTube or YouTube)", 44, 22, role="text", circle=True)
        self.save.clicked.connect(self._save)
        self.later = IconButton("clock", "Watch Later (saved in NovaTube)", 44, 22, role="text", circle=True, checkable=True)
        self.later.clicked.connect(self._toggle_later)
        self.more = IconButton("more-h", "More", 44, 22, role="text", circle=True)
        self.more.clicked.connect(self._more_menu)
        for b in (self.share, self.save, self.later, self.more):
            b.setStyleSheet(b.styleSheet() + f"QToolButton {{ border: 1px solid {theme().palette.border_strong}; }}")
            row.addWidget(b)
        root.addLayout(row)
        self.description = DescriptionPanel(ctx)
        self.description.seek_requested.connect(self.seek_requested)
        root.addWidget(self.description)
        ctx.library.playlists_changed.connect(lambda _pid: self._refresh_later())

    # ------------------------------------------------------------------ content
    def set_video(self, video: Video) -> None:
        self.video = video
        self.title.setText(video.title or "Loading…")
        parts = []
        if video.view_count is not None:
            parts.append(f"{video.view_count:,} {'watching' if video.is_live else 'views'}")
        if video.published_at:
            parts.append(parsing.relative_time(video.published_at))
        self.meta.setText(" • ".join(parts))
        while self.tags.count():
            item = self.tags.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
        for tag in [t for t in video.tags if len(t) < 28][:4]:
            chip = TagChip(tag)
            chip.clicked.connect(lambda _=False, t=tag: self.ctx.search(t))
            self.tags.addWidget(chip)
        if self.channel.id != video.channel_id:
            self.set_channel(Channel(id=video.channel_id, title=video.channel_title))
            self.avatar.set_source(video.channel_avatar, video.channel_title)
        self.channel_name.setText(video.channel_title)
        self.likes.set_video(video)
        self.description.set_video(video)
        self._refresh_later()

    def set_channel(self, channel: Channel) -> None:
        self.channel = channel
        self.channel_name.setText(channel.title)
        self.subs.setText(parsing.format_subscribers(channel.subscriber_count) if channel.subscriber_count is not None
                          else ("Subscriber count hidden" if channel.hidden_subscribers else ""))
        if channel.thumbnails:
            self.avatar.set_source(channel.avatar(104), channel.title)
        self.subscribe.set_channel(channel)
        self.join.set_channel(channel)

    def _refresh_later(self) -> None:
        if self.video is not None:
            self.later.setChecked(self.ctx.library.in_watch_later(self.video.id))

    # ------------------------------------------------------------------ actions
    def _open_channel(self) -> None:
        if self.channel.id:
            self.ctx.open_channel(self.channel.id)

    def _toggle_later(self) -> None:
        if self.video is None:
            return
        added = self.ctx.library.toggle_watch_later(self.video)
        self.later.setChecked(added)
        self.ctx.toast("Saved to Watch Later" if added else "Removed from Watch Later")

    def _save(self) -> None:
        if self.video is None:
            return
        from novatube.ui.dialogs.playlist_dialogs import SaveToPlaylistDialog

        SaveToPlaylistDialog(self.ctx, self.video, self.window()).exec()

    def _share_menu(self) -> None:
        if self.video is None:
            return
        video = self.video
        position = int(self.position_provider())
        menu = QMenu(self)
        add_action(menu, "Copy video link", "link", lambda: self.ctx.copy(video.url, "Link copied"))
        add_action(menu, f"Copy link at {parsing.format_duration(position)}", "clock",
                   lambda: self.ctx.copy(f"https://youtu.be/{video.id}?t={position}", "Link with timestamp copied"))
        add_action(menu, "Copy title and link", "copy", lambda: self.ctx.copy(f"{video.title}\n{video.url}", "Copied"))
        add_action(menu, "Open on YouTube", "external", lambda: self.ctx.open_external(video.url))
        menu.exec(self.share.mapToGlobal(QPoint(0, self.share.height() + 4)))

    def _more_menu(self) -> None:
        if self.video is None:
            return
        from novatube.ui.components.menus import video_menu

        menu = video_menu(self.ctx, self.video, self, position=self.position_provider(),
                          extra=[("Mini player", "pip", self.mini_requested.emit),
                                 ("Copy video ID", "copy", lambda: self.ctx.copy(self.video.id, "Video ID copied"))])
        menu.exec(self.more.mapToGlobal(QPoint(0, self.more.height() + 4)))
