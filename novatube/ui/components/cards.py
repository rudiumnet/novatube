"""Video, channel and playlist presentations in grid and list form."""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QPoint, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QFont, QFontMetrics, QPainter
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from novatube.services.youtube import parsing
from novatube.services.youtube.models import Channel, Playlist, Video
from novatube.ui.components.common import (
    Avatar, ClampLabel, ElidedLabel, IconButton, LinkLabel, label,
)
from novatube.ui.components.menus import video_menu
from novatube.ui.components.thumbnail import Thumbnail
from novatube.ui.themes import fonts
from novatube.ui.themes.theme_manager import theme


def video_meta(video: Video) -> str:
    if video.is_live:
        parts = ["Live now"]
        if video.view_count:
            parts.append(parsing.format_views(video.view_count, live=True))
        return " • ".join(parts)
    if video.is_upcoming:
        when = parsing.relative_time(video.scheduled_start) if video.scheduled_start else ""
        return f"Premieres {when}".strip()
    parts = []
    if video.view_count is not None:
        parts.append(parsing.format_views(video.view_count))
    when = parsing.relative_time(video.published_at)
    if when:
        parts.append(when)
    return " • ".join(parts)


class VideoCard(QWidget):
    """Grid card: thumbnail, channel avatar, two-line title, channel and stats."""

    def __init__(self, ctx, video: Video, progress: float | None = None, show_avatar: bool = True,
                 parent: QWidget | None = None):
        super().__init__(parent)
        self.ctx = ctx
        self.video = video
        self.show_avatar = show_avatar
        sp = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        sp.setHeightForWidth(True)
        self.setSizePolicy(sp)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)
        self.thumb = Thumbnail(ctx, 14)
        self.thumb.set_video(video, progress)
        self.thumb.clicked.connect(self.play)
        root.addWidget(self.thumb)

        info = QHBoxLayout()
        info.setContentsMargins(0, 0, 0, 0)
        info.setSpacing(12)
        if show_avatar:
            self.avatar = Avatar(ctx, 38)
            self.avatar.set_source(video.channel_avatar, video.channel_title)
            self.avatar.clicked.connect(self.open_channel)
            info.addWidget(self.avatar, 0, Qt.AlignmentFlag.AlignTop)
        text = QVBoxLayout()
        text.setContentsMargins(0, 0, 0, 0)
        text.setSpacing(3)
        self.title = ClampLabel(video.title, 2, fonts.ui_font(16, QFont.Weight.DemiBold), clickable=True)
        self.title.clicked.connect(self.play)
        text.addWidget(self.title)
        self.channel = LinkLabel(video.channel_title, "secondary")
        self.channel.clicked.connect(self.open_channel)
        self.channel.setFont(fonts.ui_font(14, QFont.Weight.Medium))
        text.addWidget(self.channel)
        self.meta = ElidedLabel(video_meta(video), "secondary")
        self.meta.setFont(fonts.ui_font(14, QFont.Weight.Normal))
        text.addWidget(self.meta)
        info.addLayout(text, 1)
        self.more = IconButton("more", "More actions", 30, 18)
        self.more.clicked.connect(lambda: self.show_menu(self.more.mapToGlobal(QPoint(0, self.more.height()))))
        info.addWidget(self.more, 0, Qt.AlignmentFlag.AlignTop)
        root.addLayout(info)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        thumb_h = self.thumb.heightForWidth(width)
        text_w = width - (50 if self.show_avatar else 0) - 42
        title_h = self.title.heightForWidth(max(60, text_w))
        line = QFontMetrics(fonts.ui_font(14)).lineSpacing()
        return thumb_h + 12 + max(38, title_h + 6 + 2 * line) + 4

    def sizeHint(self) -> QSize:
        return QSize(300, self.heightForWidth(300))

    def enterEvent(self, event) -> None:
        self.thumb.set_hover(True)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self.thumb.set_hover(False)
        super().leaveEvent(event)

    def contextMenuEvent(self, event) -> None:
        self.show_menu(event.globalPos())

    def show_menu(self, pos: QPoint) -> None:
        video_menu(self.ctx, self.video, self).exec(pos)

    def play(self) -> None:
        self.ctx.play(self.video)

    def open_channel(self) -> None:
        self.ctx.open_channel(self.video.channel_id)


class VideoRow(QWidget):
    """List row: thumbnail on the left, text on the right. Used by search, history, playlists, Watch Next."""

    activated = Signal(object)
    removed = Signal(object)

    def __init__(self, ctx, video: Video, thumb_width: int = 168, description: bool = False,
                 index: int | None = None, progress: float | None = None, removable: bool = False,
                 remove_tooltip: str = "Remove", active: bool = False, on_play: Callable[[Video], None] | None = None,
                 title_px: int = 15, extra_menu: list | None = None, parent: QWidget | None = None):
        super().__init__(parent)
        self.ctx = ctx
        self.video = video
        self._active = active
        self._hover = False
        self._on_play = on_play
        self._extra_menu = extra_menu
        thumb_h = round(thumb_width * 9 / 16)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(12)
        if index is not None:
            idx = QLabel(str(index))
            idx.setProperty("role", "muted")
            idx.setFixedWidth(22)
            idx.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(idx)
        self.thumb = Thumbnail(ctx, 10)
        self.thumb.setFixedSize(thumb_width, thumb_h)
        self.thumb.set_video(video, progress, thumb_width)
        self.thumb.clicked.connect(self.play)
        layout.addWidget(self.thumb, 0, Qt.AlignmentFlag.AlignTop)
        text = QVBoxLayout()
        text.setSpacing(3)
        text.setContentsMargins(0, 2, 0, 0)
        self.title = ClampLabel(video.title, 2, fonts.ui_font(title_px, QFont.Weight.DemiBold), clickable=True)
        self.title.clicked.connect(self.play)
        text.addWidget(self.title)
        self.channel = LinkLabel(video.channel_title, "secondary")
        self.channel.setFont(fonts.ui_font(13, QFont.Weight.Medium))
        self.channel.clicked.connect(lambda: ctx.open_channel(video.channel_id))
        text.addWidget(self.channel)
        self.meta = ElidedLabel(video_meta(video), "secondary")
        self.meta.setFont(fonts.ui_font(13))
        text.addWidget(self.meta)
        if description and video.description:
            desc = ClampLabel(video.description.replace("\n", " "), 2, fonts.ui_font(13), role="text_muted")
            text.addSpacing(4)
            text.addWidget(desc)
        text.addStretch(1)
        layout.addLayout(text, 1)
        side = QVBoxLayout()
        side.setSpacing(2)
        self.more = IconButton("more", "More actions", 30, 18)
        self.more.clicked.connect(lambda: self.show_menu(self.more.mapToGlobal(QPoint(0, self.more.height()))))
        side.addWidget(self.more)
        if removable:
            self.remove_btn = IconButton("close", remove_tooltip, 30, 16)
            self.remove_btn.clicked.connect(lambda: self.removed.emit(self.video))
            side.addWidget(self.remove_btn)
        side.addStretch(1)
        layout.addLayout(side)
        self.setFixedHeight(thumb_h + 12)
        theme().changed.connect(self.update)

    def set_active(self, active: bool) -> None:
        self._active = active
        self.update()

    def play(self) -> None:
        self.activated.emit(self.video)
        if self._on_play is not None:
            self._on_play(self.video)
        else:
            self.ctx.play(self.video)

    def show_menu(self, pos: QPoint) -> None:
        video_menu(self.ctx, self.video, self, extra=self._extra_menu).exec(pos)

    def contextMenuEvent(self, event) -> None:
        self.show_menu(event.globalPos())

    def enterEvent(self, event) -> None:
        self._hover = True
        self.thumb.set_hover(True)
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover = False
        self.thumb.set_hover(False)
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, _event) -> None:
        if not (self._hover or self._active):
            return
        t = theme()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        if self._active:
            p.setBrush(t.accent(0.14))
            p.drawRoundedRect(QRectF(self.rect()), 12, 12)
            p.setBrush(t.accent(1.0, scaled=False))
            p.drawRoundedRect(QRectF(0, 10, 3, self.height() - 20), 1.5, 1.5)
        else:
            p.setBrush(t.color("card"))
            p.drawRoundedRect(QRectF(self.rect()), 12, 12)


class ChannelRow(QWidget):
    """Search-result style channel entry with follow/subscribe button."""

    def __init__(self, ctx, channel: Channel, parent: QWidget | None = None):
        super().__init__(parent)
        self.ctx = ctx
        self.channel = channel
        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 8, 6, 8)
        layout.setSpacing(18)
        holder = QWidget()
        holder.setFixedWidth(360)
        hl = QHBoxLayout(holder)
        hl.setContentsMargins(0, 0, 0, 0)
        avatar = Avatar(ctx, 120)
        avatar.set_source(channel.avatar(240), channel.title)
        avatar.clicked.connect(self.open)
        hl.addWidget(avatar, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(holder)
        text = QVBoxLayout()
        text.setSpacing(4)
        name = LinkLabel(channel.title, "")
        name.setFont(fonts.ui_font(19, QFont.Weight.Bold))
        name.clicked.connect(self.open)
        text.addWidget(name)
        stats = [s for s in (channel.handle, parsing.format_subscribers(channel.subscriber_count),
                             f"{parsing.format_count(channel.video_count)} videos" if channel.video_count is not None else "") if s]
        text.addWidget(label(" • ".join(stats), "secondary"))
        if channel.description:
            text.addWidget(ClampLabel(channel.description.replace("\n", " "), 2, fonts.ui_font(13), role="text_muted"))
        text.addStretch(1)
        layout.addLayout(text, 1)
        from novatube.ui.components.subscribe import SubscribeButton

        layout.addWidget(SubscribeButton(ctx, channel), 0, Qt.AlignmentFlag.AlignVCenter)
        self.setFixedHeight(150)

    def open(self) -> None:
        self.ctx.open_channel(self.channel.id)


class PlaylistCard(QWidget):
    """Grid card for a YouTube playlist (or a local one via ``local_id``)."""

    def __init__(self, ctx, title: str, subtitle: str, thumbnail_url: str, count: int | None,
                 on_open: Callable[[], None], seed: str = "", icon_name: str = "playlists", parent: QWidget | None = None):
        super().__init__(parent)
        self.ctx = ctx
        self._on_open = on_open
        sp = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        sp.setHeightForWidth(True)
        self.setSizePolicy(sp)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(10)
        self.thumb = Thumbnail(ctx, 14)
        self.thumb.set_url(thumbnail_url, seed or title)
        self.thumb.set_overlay(f"{count}" if count is not None else "", icon_name)
        self.thumb.clicked.connect(on_open)
        root.addWidget(self.thumb)
        self.title = ClampLabel(title, 2, fonts.ui_font(16, QFont.Weight.DemiBold), clickable=True)
        self.title.clicked.connect(on_open)
        root.addWidget(self.title)
        sub = ElidedLabel(subtitle, "secondary")
        root.addWidget(sub)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        line = QFontMetrics(fonts.ui_font(14)).lineSpacing()
        return self.thumb.heightForWidth(width) + 10 + self.title.heightForWidth(width) + 10 + line + 4

    def enterEvent(self, event) -> None:
        self.thumb.set_hover(True)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self.thumb.set_hover(False)
        super().leaveEvent(event)


def playlist_card(ctx, playlist: Playlist, mine: bool = False) -> PlaylistCard:
    count = playlist.item_count
    subtitle = playlist.channel_title or ("Your YouTube playlist" if mine else "")
    if playlist.privacy and mine:
        subtitle = f"{playlist.privacy.capitalize()} • YouTube"
    return PlaylistCard(
        ctx, playlist.title, subtitle, playlist.thumbnail(640), count,
        lambda: ctx.router.navigate("playlist", source="youtube", playlist_id=playlist.id, mine=mine),
        seed=playlist.id,
    )
