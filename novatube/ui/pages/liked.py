"""Liked videos from the signed-in YouTube account (videos.list myRating=like)."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget

from novatube.services.youtube.models import Page, Video
from novatube.ui.components.cards import VideoCard
from novatube.ui.components.common import Button, StateView, label
from novatube.ui.components.grid import GridWidget
from novatube.ui.pages.base import ScrollPage
from novatube.ui.themes import fonts


class LikedPage(ScrollPage):
    title = "Liked Videos"
    route = "liked"

    def __init__(self, ctx, parent: QWidget | None = None):
        super().__init__(ctx, parent, spacing=16)
        self.videos: list[Video] = []
        self._token = ""
        header = QHBoxLayout()
        title = QLabel("Liked Videos")
        title.setFont(fonts.display_font(32))
        header.addWidget(title)
        header.addStretch(1)
        self.play = Button("Play all", "primary", "play")
        self.play.clicked.connect(lambda: ctx.play_all(self.videos))
        self.shuffle = Button("Shuffle", "outline", "shuffle")
        self.shuffle.clicked.connect(lambda: ctx.play_all(self.videos, shuffle=True))
        header.addWidget(self.play)
        header.addWidget(self.shuffle)
        self.content.addLayout(header)
        self.content.addWidget(label("From your YouTube account. Like or unlike videos on the watch page.", "muted"))
        self.state = StateView()
        self.content.addWidget(self.state)
        self.grid = GridWidget()
        self.grid.set_density(ctx.settings.get("interface.card_density"))
        self.content.addWidget(self.grid)
        self.more = Button("Load more", "outline", "chevron-down")
        self.more.clicked.connect(lambda: self.load(append=True))
        self.content.addWidget(self.more, 0, Qt.AlignmentFlag.AlignHCenter)
        self.content.addStretch(1)
        ctx.account.state_changed.connect(lambda: self.isVisible() and self.load())

    def on_enter(self, params) -> None:
        super().on_enter(params)
        self.load()

    def refresh(self) -> None:
        self.ctx.youtube.invalidate("mine:liked:")
        self.load()

    def load(self, append: bool = False) -> None:
        gen = self._generation if append else self.next_generation()
        if not append:
            self._token = ""
            self.videos = []
            self.grid.clear()
            self.more.hide()
        self.play.setEnabled(False)
        self.shuffle.setEnabled(False)
        if not self.ctx.signed_in():
            text = ("Liked videos live on your YouTube account. Sign in with Google to see them here."
                    if not self.ctx.demo else "Google sign-in isn't available in demo mode.")
            self.state.show_empty("heart", "Sign in to see your liked videos", text,
                                  "" if self.ctx.demo else "Sign in with Google",
                                  None if self.ctx.demo else (lambda: self.ctx.require_sign_in("Sign in to see your liked videos.")))
            self.state.show()
            return
        if not append:
            self.state.show_loading()
            self.state.show()
        self.run(self.ctx.youtube.liked_videos, self._token, on_done=self._loaded,
                 on_error=lambda e: self.show_error_state(self.state, e, self.load), generation=gen)

    def _loaded(self, page: Page[Video]) -> None:
        self.state.hide()
        progress = self.ctx.library.progress_map([v.id for v in page.items])
        for video in page.items:
            self.grid.add(VideoCard(self.ctx, video, progress.get(video.id)))
        self.videos.extend(page.items)
        self._token = page.next_page_token
        self.more.setVisible(page.has_more)
        self.play.setEnabled(bool(self.videos))
        self.shuffle.setEnabled(bool(self.videos))
        if not self.videos:
            self.state.show_empty("heart", "No liked videos yet")
            self.state.show()
