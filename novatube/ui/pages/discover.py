"""Discover: trending charts by category, live streams and game development picks."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QButtonGroup, QHBoxLayout, QLabel, QWidget

from novatube.services.youtube.errors import ApiError, NotFoundError
from novatube.services.youtube.models import Category, Page, Video
from novatube.ui.components.cards import VideoCard
from novatube.ui.components.common import Button, StateView, clear_layout, label
from novatube.ui.components.grid import GridWidget
from novatube.ui.pages.base import ScrollPage
from novatube.ui.themes import fonts

SPECIALS = [("", "Trending", "discover"), ("live", "Live now", "live"), ("gamedev", "Game Dev", "code")]
GAMEDEV_QUERY = "game development devlog"


class DiscoverPage(ScrollPage):
    title = "Discover"
    route = "discover"

    def __init__(self, ctx, parent: QWidget | None = None):
        super().__init__(ctx, parent, spacing=16)
        self.category = ""
        self.special = ""
        self._token = ""
        self._categories: list[Category] = []
        header = QHBoxLayout()
        self.heading = QLabel("Discover")
        self.heading.setFont(fonts.display_font(32))
        header.addWidget(self.heading)
        header.addStretch(1)
        self.region = label("", "secondary")
        header.addWidget(self.region)
        self.content.addLayout(header)
        self.chip_row = QHBoxLayout()
        self.chip_row.setSpacing(8)
        self.content.addLayout(self.chip_row)
        self.group = QButtonGroup(self)
        self.note = label("", "muted")
        self.note.setWordWrap(True)
        self.content.addWidget(self.note)
        self.state = StateView()
        self.content.addWidget(self.state)
        self.grid = GridWidget()
        self.grid.set_density(ctx.settings.get("interface.card_density"))
        self.content.addWidget(self.grid)
        self.more = Button("Load more", "outline", "chevron-down")
        self.more.clicked.connect(lambda: self.load(append=True))
        self.content.addWidget(self.more, 0, Qt.AlignmentFlag.AlignHCenter)
        self.content.addStretch(1)
        ctx.settings.changed.connect(lambda k, v: k == "interface.card_density" and self.grid.set_density(v))
        self._build_chips()
        # Not tied to the page generation: categories are independent of the grid being shown.
        ctx.run(ctx.youtube.categories, on_done=self._categories_loaded, on_error=lambda _e: None, owner=self)

    def on_enter(self, params) -> None:
        super().on_enter(params)
        category = str(params.get("category", "") or "")
        special = str(params.get("special", "") or "")
        if self.grid.widgets() and category == self.category and special == self.special:
            return
        self.category, self.special = category, special
        self._sync_chips()
        self.load()

    def refresh(self) -> None:
        self.load()

    # ------------------------------------------------------------------ chips
    def _categories_loaded(self, categories: list[Category]) -> None:
        self._categories = [c for c in categories if c.assignable]
        self._build_chips()

    def _build_chips(self) -> None:
        clear_layout(self.chip_row)
        for b in self.group.buttons():
            self.group.removeButton(b)
        for key, text, icon in SPECIALS:
            self._chip(text, icon, lambda k=key: self.ctx.router.navigate("discover", special=k) if k
                       else self.ctx.router.navigate("discover"), ("special", key))
        for cat in self._categories:
            self._chip(cat.title, None, lambda c=cat.id: self.ctx.router.navigate("discover", category=c), ("category", cat.id))
        self.chip_row.addStretch(1)
        self._sync_chips()

    def _chip(self, text: str, icon: str | None, action, key: tuple[str, str]) -> None:
        chip = Button(text, "chip", icon, icon_size=15)
        chip.setCheckable(True)
        chip.setProperty("key", key)
        chip.clicked.connect(action)
        self.group.addButton(chip)
        self.chip_row.addWidget(chip)

    def _sync_chips(self) -> None:
        wanted = ("special", self.special) if self.special or not self.category else ("category", self.category)
        for b in self.group.buttons():
            b.setChecked(tuple(b.property("key")) == wanted)
        name = next((c.title for c in self._categories if c.id == self.category), "")
        title = {"live": "Live now", "gamedev": "Game Development"}.get(self.special, name or "Trending")
        self.heading.setText(title)
        self.region.setText(f"Region: {self.ctx.youtube.region}")

    # ------------------------------------------------------------------ loading
    def load(self, append: bool = False) -> None:
        gen = self._generation if append else self.next_generation()
        if not append:
            self._token = ""
            self.grid.clear()
            self.state.show()
            self.state.show_loading()
            self.more.hide()
            self.note.hide()
        self.more.setEnabled(False)
        self.run(self._fetch, self.special, self.category, self._token, on_done=self._loaded,
                 on_error=self._failed, generation=gen)

    def _fetch(self, special: str, category: str, token: str) -> tuple[list[Video], str, str]:
        yt = self.ctx.youtube
        if special == "live":
            page = yt.search("", kind="video", event_type="live", order="viewCount", page_token=token, max_results=24)
            return [i.video for i in page.items if i.video], page.next_page_token, "Live streams use YouTube search (100 quota units per page)."
        if special == "gamedev":
            page = yt.search(GAMEDEV_QUERY, kind="video", order="relevance", page_token=token, max_results=24)
            return [i.video for i in page.items if i.video], page.next_page_token, "Game development picks use YouTube search (100 quota units per page)."
        try:
            page: Page[Video] = yt.trending(category, token, 24)
            return page.items, page.next_page_token, ""
        except (NotFoundError, ApiError):
            if not category:
                raise
            # Some categories have no "most popular" chart in some regions; fall back to search.
            result = yt.search("", kind="video", order="viewCount", category_id=category, page_token=token, max_results=24)
            return ([i.video for i in result.items if i.video], result.next_page_token,
                    "YouTube has no trending chart for this category here, so these are popular videos from search "
                    "(100 quota units per page).")

    def _loaded(self, result) -> None:
        videos, token, note = result
        self.state.hide()
        self.more.setEnabled(True)
        videos = self.ctx.library.filter_hidden(videos)
        progress = self.ctx.library.progress_map([v.id for v in videos])
        for video in videos:
            self.grid.add(VideoCard(self.ctx, video, progress.get(video.id)))
        self._token = token
        self.more.setVisible(bool(token))
        self.note.setText(note)
        self.note.setVisible(bool(note))
        if not self.grid.widgets():
            self.state.show()
            self.state.show_empty("discover", "Nothing here right now", "Try another category.")

    def _failed(self, exc: BaseException) -> None:
        self.more.setEnabled(True)
        if self.grid.widgets():
            self.ctx.error_toast(exc)
            return
        self.state.show()
        self.show_error_state(self.state, exc, self.load)
