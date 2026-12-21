"""Subscriptions: latest uploads from YouTube subscriptions and local follows (via public RSS feeds)."""
from __future__ import annotations

import time

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from novatube.services.youtube import parsing
from novatube.services.youtube.models import Video
from novatube.ui.components.cards import VideoCard
from novatube.ui.components.common import Avatar, Button, ElidedLabel, StateView, label
from novatube.ui.components.grid import GridWidget, Shelf
from novatube.ui.pages.base import ScrollPage
from novatube.ui.themes import fonts

FILTERS = [("all", "All"), ("today", "Today"), ("week", "This week"), ("unwatched", "Unwatched")]


class ChannelChip(QWidget):
    def __init__(self, ctx, channel_id: str, title: str, avatar: str, local: bool, parent: QWidget | None = None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        pic = Avatar(ctx, 64)
        pic.set_source(avatar, title)
        pic.clicked.connect(lambda: ctx.open_channel(channel_id))
        pic.setToolTip(f"{title} — {'followed in NovaTube' if local else 'YouTube subscription'}")
        layout.addWidget(pic, 0, Qt.AlignmentFlag.AlignHCenter)
        name = ElidedLabel(title, "secondary")
        name.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        name.setFixedWidth(88)
        layout.addWidget(name)
        self.setFixedSize(QSize(92, 96))


class SubscriptionsPage(ScrollPage):
    title = "Subscriptions"
    route = "subscriptions"

    def __init__(self, ctx, parent: QWidget | None = None):
        super().__init__(ctx, parent, spacing=16)
        self._videos: list[Video] = []
        self._loaded_at = 0.0
        self._filter = "all"
        header = QHBoxLayout()
        title = QLabel("Subscriptions")
        title.setFont(fonts.display_font(32))
        header.addWidget(title)
        header.addStretch(1)
        self.source_label = label("", "muted")
        header.addWidget(self.source_label)
        refresh = Button("Refresh", "outline", "refresh", size="sm")
        refresh.clicked.connect(lambda: self.load(force=True))
        header.addWidget(refresh)
        self.content.addLayout(header)
        self.shelf = Shelf(spacing=10)
        self.content.addWidget(self.shelf)
        chips = QHBoxLayout()
        self.group = QButtonGroup(self)
        for key, text in FILTERS:
            chip = Button(text, "chip")
            chip.setCheckable(True)
            chip.setChecked(key == "all")
            chip.clicked.connect(lambda _=False, k=key: self._set_filter(k))
            self.group.addButton(chip)
            chips.addWidget(chip)
        chips.addStretch(1)
        self.content.addLayout(chips)
        self.state = StateView()
        self.content.addWidget(self.state)
        self.grid = GridWidget()
        self.grid.set_density(ctx.settings.get("interface.card_density"))
        self.content.addWidget(self.grid)
        self.content.addStretch(1)
        ctx.settings.changed.connect(lambda k, v: k == "interface.card_density" and self.grid.set_density(v))
        ctx.library.follows_changed.connect(lambda: setattr(self, "_loaded_at", 0.0))
        ctx.account.state_changed.connect(lambda: setattr(self, "_loaded_at", 0.0))

    def on_enter(self, params) -> None:
        super().on_enter(params)
        if time.time() - self._loaded_at > 15 * 60:
            self.load()

    def refresh(self) -> None:
        self.load(force=True)

    def load(self, force: bool = False) -> None:
        gen = self.next_generation()
        self.state.show()
        self.state.show_loading("Checking your channels for new uploads…")
        self.grid.clear()
        if force:
            for cid, _t, _a in self.ctx.recommendations.subscription_channels():
                self.ctx.youtube.invalidate(f"rss:{cid}")
        self.run(self._fetch, on_done=self._loaded, on_error=lambda e: self.show_error_state(self.state, e, self.load),
                 generation=gen)

    def _fetch(self):
        channels = self.ctx.recommendations.subscription_channels()
        local_ids = self.ctx.library.followed_ids()
        videos = self.ctx.youtube.feeds([cid for cid, _t, _a in channels[:80]], per_channel=8)
        videos.sort(key=lambda v: parsing.timestamp(v.published_at), reverse=True)
        top = self.ctx.youtube.enrich(videos[:96])
        top = self.ctx.youtube.attach_avatars(top)
        return channels, local_ids, top

    def _loaded(self, result) -> None:
        channels, local_ids, videos = result
        self._loaded_at = time.time()
        self.shelf.clear()
        for cid, title, avatar in channels:
            self.shelf.add(ChannelChip(self.ctx, cid, title, avatar, cid in local_ids))
        self.shelf.setVisible(bool(channels))
        n_local = sum(1 for cid, _t, _a in channels if cid in local_ids)
        self.source_label.setText(f"{len(channels) - n_local} YouTube subscriptions · {n_local} local follows")
        self._videos = self.ctx.library.filter_hidden(videos)
        if not channels:
            text = ("Follow channels with the Follow button (stored in NovaTube only) or sign in with Google to see "
                    "your YouTube subscriptions here. Uploads are read from public channel feeds, so this page uses "
                    "almost no API quota.")
            self.state.show_empty("subscriptions", "No channels yet", text,
                                  "Sign in with Google" if not self.ctx.signed_in() else "",
                                  (lambda: self.ctx.require_sign_in("Sign in to load your YouTube subscriptions."))
                                  if not self.ctx.signed_in() else None,
                                  "Discover channels", lambda: self.ctx.router.navigate("discover"))
            self.state.show()
            return
        self._render()

    def _set_filter(self, key: str) -> None:
        self._filter = key
        self._render()

    def _render(self) -> None:
        self.grid.clear()
        now = time.time()
        videos = self._videos
        if self._filter == "today":
            videos = [v for v in videos if now - parsing.timestamp(v.published_at) < 86400]
        elif self._filter == "week":
            videos = [v for v in videos if now - parsing.timestamp(v.published_at) < 7 * 86400]
        elif self._filter == "unwatched":
            watched = self.ctx.library.repos.history.watched_ids()
            videos = [v for v in videos if v.id not in watched]
        progress = self.ctx.library.progress_map([v.id for v in videos])
        for video in videos:
            self.grid.add(VideoCard(self.ctx, video, progress.get(video.id)))
        if videos:
            self.state.hide()
        else:
            self.state.show()
            self.state.show_empty("check-circle", "You're all caught up", "No uploads match this filter.")
