"""Home: featured carousel, category tiles, continue watching and the For You feed."""
from __future__ import annotations

import time

from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QHBoxLayout, QMenu, QWidget

from novatube.services.recommendations.engine import FeedResult
from novatube.services.youtube.models import Video
from novatube.ui.components.cards import VideoCard
from novatube.ui.components.common import Button, IconButton, SectionHeader, StateView
from novatube.ui.components.featured import CategoryCard, FeaturedCarousel
from novatube.ui.components.grid import GridWidget, Shelf
from novatube.ui.components.menus import add_action, add_header
from novatube.ui.pages.base import ScrollPage

CATEGORIES = [
    ("gamepad", "Gaming", True, {"category": "20"}),
    ("music", "Music", True, {"category": "10"}),
    ("cpu", "Tech", False, {"category": "28"}),
    ("film", "Movies & Series", True, {"category": "1"}),
    ("live", "Live", True, {"special": "live"}),
    ("code", "Game Dev", False, {"special": "gamedev"}),
    ("grid", "More", False, {}),
]
PAGE_SIZE = 24


class HomePage(ScrollPage):
    title = "Home"
    route = "home"

    def __init__(self, ctx, parent: QWidget | None = None):
        super().__init__(ctx, parent)
        self._loaded_at = 0.0
        self._feed: list[Video] = []
        self._shown = 0

        self.carousel = FeaturedCarousel(ctx)
        self.carousel.watch.connect(ctx.play)
        self.carousel.info.connect(self._more_info)
        self.content.addWidget(self.carousel)

        tiles = QHBoxLayout()
        tiles.setSpacing(14)
        for icon, text, tinted, params in CATEGORIES:
            card = CategoryCard(icon, text, tinted)
            card.clicked.connect(lambda _=False, p=params: ctx.router.navigate("discover", **p))
            tiles.addWidget(card)
        self.content.addLayout(tiles)

        self.continue_header = SectionHeader("Continue Watching")
        clear_btn = Button("History", "link", "arrow-right")
        clear_btn.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        clear_btn.clicked.connect(lambda: ctx.router.navigate("history"))
        self.continue_header.add_action(clear_btn)
        self.content.addWidget(self.continue_header)
        self.continue_shelf = Shelf()
        self.content.addWidget(self.continue_shelf)

        self.feed_header = SectionHeader("For You")
        self.density_btn = IconButton("grid", "Card density", 36, 20)
        self.density_btn.clicked.connect(self._density_menu)
        self.feed_header.add_action(self.density_btn)
        refresh = IconButton("refresh", "Refresh recommendations", 36, 20)
        refresh.clicked.connect(lambda: self.load(force=True))
        self.feed_header.add_action(refresh)
        customize = Button("Customize", "outline", "sliders-v", size="sm")
        customize.clicked.connect(self._customize)
        self.feed_header.add_action(customize)
        self.content.addWidget(self.feed_header)
        self.state = StateView(min_height=320)
        self.content.addWidget(self.state)
        self.grid = GridWidget()
        self.grid.set_density(ctx.settings.get("interface.card_density"))
        self.content.addWidget(self.grid)
        self.more_btn = Button("Show more", "outline", "chevron-down")
        self.more_btn.clicked.connect(self._show_more)
        self.content.addWidget(self.more_btn, 0, Qt.AlignmentFlag.AlignHCenter)
        self.notes = Button("", "link")
        self.notes.hide()
        self.content.addWidget(self.notes, 0, Qt.AlignmentFlag.AlignHCenter)
        self.content.addStretch(1)

        ctx.settings.changed.connect(self._setting_changed)
        ctx.library.hidden_changed.connect(self._hidden_changed)
        self._apply_visibility()

    # ------------------------------------------------------------------ lifecycle
    def on_enter(self, params) -> None:
        super().on_enter(params)
        self._refresh_continue()
        if not self._feed or time.time() - self._loaded_at > 20 * 60:
            self.load()

    def refresh(self) -> None:
        self.load(force=True)

    def load(self, force: bool = False) -> None:
        gen = self.next_generation()
        if not self._feed:
            self.state.show_loading("Building your feed…")
            self.state.show()
            self.grid.hide()
            self.more_btn.hide()
        self.run(self.ctx.recommendations.build, force, on_done=self._loaded, on_error=self._failed, generation=gen)

    def _loaded(self, result: FeedResult) -> None:
        self._loaded_at = time.time()
        self._feed = self.ctx.library.filter_hidden(result.videos)
        if self.ctx.settings.get("interface.show_featured", True) and result.featured:
            self.carousel.set_slides(result.featured)
            self.carousel.show()
        elif not result.featured:
            self.carousel.hide()
        self.grid.clear()
        self._shown = 0
        if not self._feed:
            self.state.show_empty("discover", "Nothing to recommend yet",
                                  "Follow some channels, add interests or watch a few videos — your feed learns from them.",
                                  "Customize feed", self._customize, "Explore Discover", lambda: self.ctx.router.navigate("discover"))
            self.state.show()
            self.grid.hide()
            self.more_btn.hide()
        else:
            self.state.hide()
            self.grid.show()
            self._show_more()
        if result.notes:
            self.notes.setText(" ".join(result.notes))
            self.notes.show()
        else:
            self.notes.hide()

    def _failed(self, exc: BaseException) -> None:
        if self._feed:
            self.ctx.error_toast(exc, "Couldn't refresh your feed: ")
            return
        self.carousel.hide()
        self.grid.hide()
        self.more_btn.hide()
        self.state.show()
        self.show_error_state(self.state, exc, lambda: self.load(force=True))

    def _show_more(self) -> None:
        batch = self._feed[self._shown:self._shown + PAGE_SIZE]
        progress = self.ctx.library.progress_map([v.id for v in batch])
        for video in batch:
            self.grid.add(VideoCard(self.ctx, video, progress.get(video.id)))
        self._shown += len(batch)
        self.more_btn.setVisible(self._shown < len(self._feed))

    def _refresh_continue(self) -> None:
        self.continue_shelf.clear()
        entries = self.ctx.library.continue_watching(12) if self.ctx.settings.get("interface.show_continue", True) else []
        for entry in entries:
            video = Video.from_dict(entry.data) if entry.data else Video(id=entry.video_id, title=entry.title)
            card = VideoCard(self.ctx, video, entry.progress, show_avatar=False)
            card.setFixedWidth(300)
            card.setFixedHeight(card.heightForWidth(300))
            self.continue_shelf.add(card)
        visible = bool(entries)
        self.continue_header.setVisible(visible)
        self.continue_shelf.setVisible(visible)

    # ------------------------------------------------------------------ interactions
    def _more_info(self, video: Video) -> None:
        from novatube.ui.dialogs.video_info import VideoInfoDialog

        VideoInfoDialog(self.ctx, video, self.window()).exec()

    def _customize(self) -> None:
        from novatube.ui.dialogs.feed_dialog import FeedCustomizeDialog

        if FeedCustomizeDialog(self.ctx, self.window()).exec():
            self.load(force=True)

    def _density_menu(self) -> None:
        menu = QMenu(self)
        add_header(menu, "Card density")
        current = self.ctx.settings.get("interface.card_density")
        for value, text in (("compact", "Compact"), ("comfortable", "Comfortable"), ("spacious", "Spacious")):
            add_action(menu, text, "check" if value == current else "grid",
                                lambda _=False, v=value: self.ctx.settings.set("interface.card_density", v))
        menu.exec(self.density_btn.mapToGlobal(QPoint(0, self.density_btn.height())))

    def _setting_changed(self, key: str, value) -> None:
        if key == "interface.card_density":
            self.grid.set_density(value)
        elif key in ("interface.show_featured", "interface.show_continue"):
            self._apply_visibility()
            self._refresh_continue()

    def _apply_visibility(self) -> None:
        self.carousel.setVisible(bool(self.ctx.settings.get("interface.show_featured", True)) and bool(self.carousel.slides))

    def _hidden_changed(self) -> None:
        hidden_v, hidden_c = self.ctx.library.hidden_video_ids(), self.ctx.library.hidden_channel_ids()
        for card in self.grid.widgets():
            video = getattr(card, "video", None)
            if video is not None and (video.id in hidden_v or video.channel_id in hidden_c):
                card.hide()
        self._feed = [v for v in self._feed if v.id not in hidden_v and v.channel_id not in hidden_c]
