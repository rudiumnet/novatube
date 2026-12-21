"""Search results (YouTube Data API search.list) rendered with NovaTube components."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from novatube.services.youtube.models import Page, Playlist, SearchItem
from novatube.ui.components.cards import ChannelRow, VideoRow
from novatube.ui.components.common import Button, ClampLabel, Divider, StateView, clear_layout, label
from novatube.ui.components.thumbnail import Thumbnail
from novatube.ui.components.top_bar import DEFAULT_FILTERS, SearchFilters
from novatube.ui.pages.base import ScrollPage
from novatube.ui.themes import fonts

LABELS = {
    "kind": {"video": "Videos", "channel": "Channels", "playlist": "Playlists"},
    "published": {"hour": "Last hour", "today": "Today", "week": "This week", "month": "This month", "year": "This year"},
    "duration": {"short": "Under 4 minutes", "medium": "4–20 minutes", "long": "Over 20 minutes"},
    "order": {"date": "Newest first", "viewCount": "Most viewed", "rating": "Top rated"},
}
API_DURATION = {"short": "short", "medium": "medium", "long": "long"}


def published_after(value: str) -> str:
    if not value:
        return ""
    now = datetime.now(timezone.utc)
    delta = {"hour": timedelta(hours=1), "today": timedelta(days=1), "week": timedelta(days=7),
             "month": timedelta(days=31), "year": timedelta(days=365)}[value]
    # Rounded down to the hour so repeated searches within the hour hit the cache.
    stamp = (now - delta).replace(minute=0, second=0, microsecond=0)
    return stamp.isoformat().replace("+00:00", "Z")


class PlaylistRow(QWidget):
    def __init__(self, ctx, playlist: Playlist, parent: QWidget | None = None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(16)
        thumb = Thumbnail(ctx, 12)
        thumb.setFixedSize(360, 202)
        thumb.set_url(playlist.thumbnail(640), playlist.id)
        thumb.set_overlay(str(playlist.item_count) if playlist.item_count is not None else "", "playlists")
        open_ = lambda: ctx.router.navigate("playlist", source="youtube", playlist_id=playlist.id)  # noqa: E731
        thumb.clicked.connect(open_)
        layout.addWidget(thumb)
        text = QVBoxLayout()
        title = ClampLabel(playlist.title, 2, fonts.ui_font(18, QFont.Weight.DemiBold), clickable=True)
        title.clicked.connect(open_)
        text.addWidget(title)
        text.addWidget(label(" • ".join(x for x in (playlist.channel_title, "Playlist") if x), "secondary"))
        if playlist.description:
            text.addWidget(ClampLabel(playlist.description.replace("\n", " "), 2, fonts.ui_font(13), role="text_muted"))
        view = Button("View full playlist", "link")
        view.clicked.connect(open_)
        text.addWidget(view, 0, Qt.AlignmentFlag.AlignLeft)
        text.addStretch(1)
        layout.addLayout(text, 1)
        self.setFixedHeight(216)


class SearchPage(ScrollPage):
    title = "Search"
    route = "search"

    def __init__(self, ctx, parent: QWidget | None = None):
        super().__init__(ctx, parent, spacing=14)
        self.query = ""
        self.filters = dict(DEFAULT_FILTERS)
        self._token = ""
        header = QHBoxLayout()
        self.heading = QLabel()
        self.heading.setFont(fonts.display_font(28))
        header.addWidget(self.heading)
        header.addStretch(1)
        self.filter_btn = Button("Filters", "outline", "filter")
        self.filter_btn.clicked.connect(self._open_filters)
        header.addWidget(self.filter_btn)
        self.content.addLayout(header)
        self.chips = QHBoxLayout()
        self.chips.setSpacing(8)
        self.content.addLayout(self.chips)
        self.summary = label("", "muted")
        self.content.addWidget(self.summary)
        self.results = QVBoxLayout()
        self.results.setSpacing(8)
        self.content.addLayout(self.results)
        self.state = StateView()
        self.content.addWidget(self.state)
        self.more = Button("Load more results", "outline", "chevron-down")
        self.more.setToolTip("Each page of search results uses 100 API quota units")
        self.more.clicked.connect(lambda: self._search(append=True))
        self.content.addWidget(self.more, 0, Qt.AlignmentFlag.AlignHCenter)
        self.content.addStretch(1)

    def on_enter(self, params) -> None:
        super().on_enter(params)
        query = params.get("query", "")
        filters = {k: params.get(k, v) or v for k, v in DEFAULT_FILTERS.items()}
        if query == self.query and filters == self.filters and self.results.count():
            return
        self.query = query
        self.filters = filters
        self._search(append=False)

    def refresh(self) -> None:
        self._search(append=False)

    def _render_header(self) -> None:
        self.heading.setText(f"Results for “{self.query}”")
        clear_layout(self.chips)
        active = [(k, v) for k, v in self.filters.items() if v != DEFAULT_FILTERS[k]]
        for key, value in active:
            chip = Button(LABELS.get(key, {}).get(value, value), "chip", "close", icon_size=14)
            chip.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
            chip.setToolTip("Remove filter")
            chip.clicked.connect(lambda _=False, k=key: self._remove_filter(k))
            self.chips.addWidget(chip)
        self.chips.addStretch(1)

    def _remove_filter(self, key: str) -> None:
        params = dict(self.filters)
        params[key] = DEFAULT_FILTERS[key]
        self.ctx.search(self.query, **params)

    def _open_filters(self) -> None:
        pop = SearchFilters(self.filters, self.window())
        pop.applied.connect(lambda f: self.ctx.search(self.query, **f))
        pop.show_at(self.filter_btn, "bottom-right")

    def _search(self, append: bool) -> None:
        if not self.query:
            return
        gen = self._generation if append else self.next_generation()
        if not append:
            self._token = ""
            clear_layout(self.results)
            self.state.show()
            self.state.show_loading(f"Searching for “{self.query}”…")
            self.more.hide()
            self.summary.setText("")
            self._render_header()
            self.scroll_to_top()
        f = self.filters
        kind = f["kind"]
        if f["duration"] and kind != "video":
            kind = "video"
        self.more.setEnabled(False)
        self.run(self.ctx.youtube.search, self.query, kind=kind, order=f["order"],
                 published_after=published_after(f["published"]), duration=API_DURATION.get(f["duration"], ""),
                 page_token=self._token, on_done=self._results, on_error=self._failed, generation=gen)

    def _results(self, page: Page[SearchItem]) -> None:
        self.state.hide()
        self.more.setEnabled(True)
        hidden_v = self.ctx.library.hidden_video_ids()
        videos = [i.video for i in page.items if i.video]
        progress = self.ctx.library.progress_map([v.id for v in videos])
        for item in page.items:
            if item.video is not None:
                if item.video.id in hidden_v:
                    continue
                self.results.addWidget(VideoRow(self.ctx, item.video, 360, description=True,
                                                progress=progress.get(item.video.id), title_px=18))
            elif item.channel is not None:
                self.results.addWidget(ChannelRow(self.ctx, item.channel))
                self.results.addWidget(Divider())
            elif item.playlist is not None:
                self.results.addWidget(PlaylistRow(self.ctx, item.playlist))
        self._token = page.next_page_token
        self.more.setVisible(page.has_more)
        if page.total_results:
            self.summary.setText(f"About {page.total_results:,} results · 100 quota units per page")
        if not self.results.count():
            self.state.show()
            self.state.show_empty("search", "No results", f"Nothing matched “{self.query}”. Try different words or remove filters.")

    def _failed(self, exc: BaseException) -> None:
        self.more.setEnabled(True)
        if self.results.count():
            self.ctx.error_toast(exc)
            return
        self.state.show()
        self.show_error_state(self.state, exc, lambda: self._search(append=False))
