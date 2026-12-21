"""Channel page: banner, identity, subscribe/join and Home · Videos · Shorts · Playlists · About tabs."""
from __future__ import annotations

from PySide6.QtCore import QPoint, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (
    QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMenu, QSizePolicy, QStackedWidget, QTextBrowser, QVBoxLayout,
    QWidget,
)

from novatube.services.youtube import parsing
from novatube.services.youtube.models import Channel, Page, Playlist, Video
from novatube.ui.components.cards import VideoCard, VideoRow, playlist_card
from novatube.ui.components.common import (
    Avatar, Button, ClampLabel, IconButton, SectionHeader, StateView, clear_layout, draw_cover, label,
)
from novatube.ui.components.grid import GridWidget
from novatube.ui.components.menus import add_action
from novatube.ui.components.subscribe import JoinButton, SubscribeButton
from novatube.ui.components.tabs import UnderlineTabs
from novatube.ui.components.thumbnail import Thumbnail
from novatube.ui.pages.base import ScrollPage
from novatube.ui.themes import fonts
from novatube.ui.themes.theme_manager import theme


class ChannelBanner(QWidget):
    def __init__(self, ctx, parent: QWidget | None = None):
        super().__init__(parent)
        self.ctx = ctx
        self.title = ""
        self._pixmap: QPixmap | None = None
        sp = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        sp.setHeightForWidth(True)
        self.setSizePolicy(sp)
        theme().changed.connect(self.update)

    def set_channel(self, channel: Channel) -> None:
        self.title = channel.title
        self._pixmap = None
        self.update()
        if channel.banner:
            self.ctx.images.load(channel.banner_url(2120), self._loaded, owner=self, max_side=2200,
                                 on_error=lambda: self.ctx.images.load(channel.banner, self._loaded, owner=self, max_side=2200))

    def _loaded(self, pixmap: QPixmap) -> None:
        self._pixmap = pixmap
        self.update()

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return int(max(150, min(230, width / 6.2)))

    def sizeHint(self) -> QSize:
        return QSize(1200, 200)

    def paintEvent(self, _event) -> None:
        t = theme()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(r, 20, 20)
        p.save()
        p.setClipPath(path)
        if self._pixmap is not None:
            draw_cover(p, r, self._pixmap)
        else:
            grad = QLinearGradient(r.topLeft(), r.bottomRight())
            grad.setColorAt(0, QColor("#2A0B0F"))
            grad.setColorAt(0.5, QColor("#14151A"))
            grad.setColorAt(1, QColor("#3A0A10"))
            p.fillRect(r, grad)
            for i in range(5):
                stripe = QPainterPath()
                x = r.left() + 60 + i * 34
                stripe.moveTo(x + 70, r.top())
                stripe.lineTo(x + 86, r.top())
                stripe.lineTo(x + 16, r.bottom())
                stripe.lineTo(x, r.bottom())
                stripe.closeSubpath()
                p.fillPath(stripe, t.accent(0.25 - i * 0.04, scaled=False))
            p.setPen(QColor("#FFFFFF"))
            p.setFont(fonts.display_font(int(r.height() * 0.34)))
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, self.title)
        p.restore()
        p.setPen(QPen(t.accent(0.55), 1.2))
        p.drawRoundedRect(r, 20, 20)


class ChannelPage(ScrollPage):
    title = "Channel"
    route = "channel"

    def __init__(self, ctx, parent: QWidget | None = None):
        super().__init__(ctx, parent, spacing=18)
        self.channel: Channel | None = None
        self._tab = "home"
        self._loaded_tabs: set[str] = set()
        self._tokens: dict[str, str] = {}

        self.state = StateView()
        self.content.addWidget(self.state)
        self.page_body = QWidget()
        body = QVBoxLayout(self.page_body)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(18)
        self.content.addWidget(self.page_body)
        self.banner = ChannelBanner(ctx)
        body.addWidget(self.banner)

        header = QHBoxLayout()
        header.setSpacing(22)
        header.setContentsMargins(24, 0, 0, 0)
        self.avatar = Avatar(ctx, 140)
        header.addWidget(self.avatar)
        info = QVBoxLayout()
        info.setSpacing(4)
        name_row = QHBoxLayout()
        self.name = QLabel()
        self.name.setFont(fonts.ui_font(34, QFont.Weight.Bold))
        name_row.addWidget(self.name)
        name_row.addStretch(1)
        info.addLayout(name_row)
        self.stats = label("", "secondary")
        self.stats.setFont(fonts.ui_font(17, QFont.Weight.Medium))
        info.addWidget(self.stats)
        about_row = QHBoxLayout()
        self.summary = ClampLabel("", 1, fonts.ui_font(16, QFont.Weight.Medium), role="text_secondary", clickable=True)
        self.summary.clicked.connect(lambda: self._select("about"))
        about_row.addWidget(self.summary, 1)
        more = IconButton("chevron-right", "About this channel", 28, 18)
        more.clicked.connect(lambda: self._select("about"))
        about_row.addWidget(more)
        info.addLayout(about_row)
        header.addLayout(info, 1)
        buttons = QHBoxLayout()
        buttons.setSpacing(10)
        self.subscribe = SubscribeButton(ctx, Channel(id=""))
        self.join = JoinButton(ctx, Channel(id=""))
        self.menu_btn = IconButton("more", "More", 44, 22, role="text", circle=True)
        self.menu_btn.clicked.connect(self._menu)
        buttons.addWidget(self.subscribe)
        buttons.addWidget(self.join)
        buttons.addWidget(self.menu_btn)
        header.addLayout(buttons)
        body.addLayout(header)

        self.tabs = UnderlineTabs()
        for key, text in (("home", "Home"), ("videos", "Videos"), ("shorts", "Shorts"), ("playlists", "Playlists")):
            self.tabs.add_tab(key, text)
        self.tabs.add_tab("community", "Community", external=True).setToolTip(
            "Community posts aren't available through YouTube's API — opens the channel's posts on youtube.com")
        self.tabs.add_tab("about", "About")
        self.tabs.add_tab("search", "", "search").setToolTip("Search this channel (100 API units per search)")
        self.tabs.changed.connect(self._select)
        self.tabs.external_clicked.connect(self._external_tab)
        body.addWidget(self.tabs)
        self.stack = QStackedWidget()
        body.addWidget(self.stack)
        self.panes: dict[str, QWidget] = {}
        for key in ("home", "videos", "shorts", "playlists", "about", "search"):
            pane = QWidget()
            layout = QVBoxLayout(pane)
            layout.setContentsMargins(0, 6, 0, 0)
            layout.setSpacing(18)
            self.panes[key] = pane
            self.stack.addWidget(pane)
        ctx.settings.changed.connect(self._setting)

    # ------------------------------------------------------------------ lifecycle
    def on_enter(self, params) -> None:
        super().on_enter(params)
        channel_id = params.get("channel_id") or ""
        handle = params.get("handle") or ""
        if self.channel is not None and channel_id and self.channel.id == channel_id:
            return
        self.load(channel_id, handle)

    def refresh(self) -> None:
        if self.channel is not None:
            self.ctx.youtube.invalidate(f"channel:{self.channel.id}")
            self.load(self.channel.id, "")

    def load(self, channel_id: str, handle: str) -> None:
        gen = self.next_generation()
        self.channel = None
        self._loaded_tabs.clear()
        self._tokens.clear()
        self.page_body.hide()
        self.state.show()
        self.state.show_loading()
        fn = (lambda: self.ctx.youtube.channel(channel_id)) if channel_id else (lambda: self.ctx.youtube.channel_by_handle(handle))
        self.run(fn, on_done=self._loaded, on_error=lambda e: self.show_error_state(self.state, e, lambda: self.load(channel_id, handle)),
                 generation=gen)

    def _loaded(self, channel: Channel) -> None:
        self.channel = channel
        self.state.hide()
        self.page_body.show()
        self.scroll_to_top()
        self.banner.set_channel(channel)
        self.avatar.set_source(channel.avatar(280), channel.title)
        self.name.setText(channel.title)
        stats = [channel.handle, parsing.format_subscribers(channel.subscriber_count),
                 f"{parsing.format_count(channel.video_count)} videos" if channel.video_count is not None else ""]
        self.stats.setText(" • ".join(s for s in stats if s))
        self.summary.setText((channel.description or "").replace("\n", " ") or "No description")
        self.subscribe.set_channel(channel)
        self.join.set_channel(channel)
        for pane in self.panes.values():
            clear_layout(pane.layout())
        self._select("home")

    def _setting(self, key: str, value) -> None:
        if key == "interface.card_density":
            for grid in self.findChildren(GridWidget):
                grid.set_density(value)

    # ------------------------------------------------------------------ tabs
    def _select(self, key: str) -> None:
        self._tab = key
        self.tabs.set_current(key)
        self.stack.setCurrentWidget(self.panes[key])
        if key not in self._loaded_tabs and self.channel is not None:
            self._loaded_tabs.add(key)
            getattr(self, f"_load_{key}")()

    def _external_tab(self, key: str) -> None:
        if key == "community" and self.channel is not None:
            base = f"https://www.youtube.com/{self.channel.handle}" if self.channel.handle else self.channel.url
            self.ctx.open_external(base + "/posts")

    def _grid(self) -> GridWidget:
        grid = GridWidget()
        grid.set_density(self.ctx.settings.get("interface.card_density"))
        return grid

    def _pane_state(self, key: str) -> StateView:
        state = StateView(min_height=220)
        self.panes[key].layout().addWidget(state)
        return state

    # Home -------------------------------------------------------------
    def _load_home(self) -> None:
        channel = self.channel
        layout = self.panes["home"].layout()
        state = self._pane_state("home")
        if channel.trailer:
            layout.insertWidget(0, self._trailer(channel.trailer))
        header = SectionHeader("Latest Videos")
        play_all = Button("Play All", "link", "play")
        header.add_action(play_all)
        layout.addWidget(header)
        grid = self._grid()
        layout.addWidget(grid)

        def done(page: Page[Video]) -> None:
            state.hide()
            progress = self.ctx.library.progress_map([v.id for v in page.items])
            for video in page.items[:12]:
                grid.add(VideoCard(self.ctx, video, progress.get(video.id), show_avatar=False))
            play_all.clicked.connect(lambda: self.ctx.play_all(page.items))
            if not page.items:
                state.show_empty("subscriptions", "No uploads yet")
                state.show()
            self._load_sections()

        self.run(self.ctx.youtube.channel_videos, channel.id, on_done=done,
                 on_error=lambda e: self.show_error_state(state, e, self._reload_tab))

    def _trailer(self, video_id: str) -> QWidget:
        box = QWidget()
        row = QHBoxLayout(box)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(22)
        thumb = Thumbnail(self.ctx, 14)
        thumb.setFixedSize(480, 270)
        row.addWidget(thumb)
        text = QVBoxLayout()
        kicker = label("CHANNEL TRAILER", "accent")
        text.addWidget(kicker)
        title = ClampLabel("", 2, fonts.ui_font(22, QFont.Weight.Bold), clickable=True)
        text.addWidget(title)
        meta = label("", "secondary")
        text.addWidget(meta)
        desc = ClampLabel("", 4, fonts.ui_font(15), role="text_secondary")
        text.addWidget(desc)
        watch = Button("Watch trailer", "primary", "play")
        text.addWidget(watch, 0, Qt.AlignmentFlag.AlignLeft)
        text.addStretch(1)
        row.addLayout(text, 1)

        def done(video: Video) -> None:
            thumb.set_video(video, None, 480)
            title.setText(video.title)
            from novatube.ui.components.cards import video_meta

            meta.setText(video_meta(video))
            desc.setText(video.description)
            for w in (thumb.clicked, title.clicked, watch.clicked):
                w.connect(lambda *_: self.ctx.play(video))

        self.run(self.ctx.youtube.video, video_id, on_done=done, on_error=lambda _e: box.hide())
        return box

    def _load_sections(self) -> None:
        channel = self.channel
        layout = self.panes["home"].layout()

        def done(sections) -> None:
            shown = 0
            for section in sections:
                if section.type not in ("singlePlaylist", "multiplePlaylists") or not section.playlist_ids:
                    continue
                for playlist_id in section.playlist_ids[:1 if section.type == "singlePlaylist" else 2]:
                    if shown >= 3:
                        return
                    shown += 1
                    self._playlist_section(layout, playlist_id, section.title)

        self.run(self.ctx.youtube.channel_sections, channel.id, on_done=done, on_error=lambda _e: None)

    def _playlist_section(self, layout, playlist_id: str, title: str) -> None:
        header = SectionHeader(title or "Playlist")
        view_all = Button("View all", "link", "arrow-right")
        view_all.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        view_all.clicked.connect(lambda: self.ctx.router.navigate("playlist", source="youtube", playlist_id=playlist_id))
        header.add_action(view_all)
        grid = self._grid()
        layout.addWidget(header)
        layout.addWidget(grid)

        def done(page: Page[Video]) -> None:
            if not page.items:
                header.hide()
                grid.hide()
                return
            for video in page.items[:8]:
                grid.add(VideoCard(self.ctx, video, show_avatar=False))
            if not title:
                self.run(self.ctx.youtube.playlist, playlist_id, on_done=lambda pl: header.title.setText(pl.title),
                         on_error=lambda _e: None)

        self.run(self.ctx.youtube.playlist_videos, playlist_id, "", 8, on_done=done,
                 on_error=lambda _e: (header.hide(), grid.hide()))

    def _reload_tab(self) -> None:
        key = self._tab
        clear_layout(self.panes[key].layout())
        self._loaded_tabs.discard(key)
        self._select(key)

    # Videos / Shorts ------------------------------------------------------
    def _load_videos(self) -> None:
        self._paged_videos("videos", lambda token: self.ctx.youtube.channel_videos(self.channel.id, token), sortable=True)

    def _load_shorts(self) -> None:
        self._paged_videos("shorts", lambda token: self.ctx.youtube.channel_shorts(self.channel.id, token), shorts=True)

    def _paged_videos(self, key: str, fetch, sortable: bool = False, shorts: bool = False) -> None:
        layout = self.panes[key].layout()
        if sortable:
            chips = QHBoxLayout()
            latest = Button("Latest", "chip")
            popular = Button("Popular", "chip")
            popular.setToolTip("Sorted by views via YouTube search (100 API units per page)")
            for b in (latest, popular):
                b.setCheckable(True)
                chips.addWidget(b)
            latest.setChecked(True)
            chips.addStretch(1)
            layout.addLayout(chips)
        grid = self._grid()
        if shorts:
            grid.grid.set_min_item_width(190)
        layout.addWidget(grid)
        state = self._pane_state(key)
        more = Button("Load more", "outline", "chevron-down")
        more.hide()
        layout.addWidget(more, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addStretch(1)
        current = {"fetch": fetch, "token": ""}

        def load(reset: bool = False) -> None:
            if reset:
                grid.clear()
                current["token"] = ""
                state.show()
                state.show_loading()
            more.setEnabled(False)
            self.run(current["fetch"], current["token"], on_done=done,
                     on_error=lambda e: (more.setEnabled(True), self.show_error_state(state, e, lambda: load(True))))

        def done(page: Page[Video]) -> None:
            state.hide()
            progress = self.ctx.library.progress_map([v.id for v in page.items])
            for video in page.items:
                card = ShortCard(self.ctx, video) if shorts else VideoCard(self.ctx, video, progress.get(video.id), show_avatar=False)
                grid.add(card)
            current["token"] = page.next_page_token
            more.setVisible(page.has_more)
            more.setEnabled(True)
            if not grid.widgets():
                state.show()
                state.show_empty("play" if shorts else "subscriptions",
                                 "No Shorts here" if shorts else "No videos here",
                                 "YouTube doesn't list any Shorts for this channel." if shorts else "")

        more.clicked.connect(lambda: load(False))
        if sortable:
            def sort(popular_mode: bool) -> None:
                latest.setChecked(not popular_mode)
                popular.setChecked(popular_mode)
                current["fetch"] = (lambda token: self.ctx.youtube.channel_popular(self.channel.id, token)) if popular_mode else fetch
                load(True)

            latest.clicked.connect(lambda: sort(False))
            popular.clicked.connect(lambda: sort(True))
        load(True)

    # Playlists ---------------------------------------------------------------
    def _load_playlists(self) -> None:
        layout = self.panes["playlists"].layout()
        grid = self._grid()
        layout.addWidget(grid)
        state = self._pane_state("playlists")
        more = Button("Load more", "outline", "chevron-down")
        more.hide()
        layout.addWidget(more, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addStretch(1)
        token = {"value": ""}

        def load() -> None:
            self.run(self.ctx.youtube.channel_playlists, self.channel.id, token["value"], on_done=done,
                     on_error=lambda e: self.show_error_state(state, e, load))

        def done(page: Page[Playlist]) -> None:
            state.hide()
            for playlist in page.items:
                grid.add(playlist_card(self.ctx, playlist))
            token["value"] = page.next_page_token
            more.setVisible(page.has_more)
            if not grid.widgets():
                state.show()
                state.show_empty("playlists", "No public playlists")

        more.clicked.connect(load)
        load()

    # About -------------------------------------------------------------------
    def _load_about(self) -> None:
        channel = self.channel
        layout = self.panes["about"].layout()
        row = QHBoxLayout()
        row.setSpacing(40)
        left = QVBoxLayout()
        left.addWidget(label("Description", "h3"))
        browser = QTextBrowser()
        browser.setOpenLinks(False)
        browser.anchorClicked.connect(lambda url: self.ctx.open_url(url.toString()) if not url.toString().startswith("nova://hashtag/")
                                      else self.ctx.search("#" + url.toString().rsplit("/", 1)[1]))
        browser.setHtml(f'<div style="color:{theme().palette.text}; font-size:15px; line-height:140%;">'
                        f'{parsing.description_html(channel.description or "No description.", theme().palette.accent_fg)}</div>')
        browser.setMinimumHeight(240)
        left.addWidget(browser)
        links = parsing.extract_links(channel.description)
        if links:
            left.addWidget(label("Links", "h3"))
            grid = QGridLayout()
            grid.setHorizontalSpacing(10)
            grid.setVerticalSpacing(8)
            for i, (name, url) in enumerate(links):
                btn = Button(name, "outline", "link", size="sm")
                btn.setToolTip(url)
                btn.clicked.connect(lambda _=False, u=url: self.ctx.open_url(u))
                grid.addWidget(btn, i // 3, i % 3)
            left.addLayout(grid)
            left.addWidget(label("Links are taken from the channel description (the API doesn't expose the links "
                                 "section of channel pages).", "muted", wrap=True))
        row.addLayout(left, 3)
        right = QVBoxLayout()
        right.addWidget(label("Stats", "h3"))
        stats = [
            ("calendar", f"Joined {parsing.format_date(channel.published_at)}" if channel.published_at else ""),
            ("eye", f"{channel.view_count:,} views" if channel.view_count is not None else ""),
            ("subscriptions", f"{channel.video_count:,} videos" if channel.video_count is not None else ""),
            ("user", parsing.format_subscribers(channel.subscriber_count) if channel.subscriber_count is not None else "Subscriber count hidden"),
            ("globe", channel.country or ""),
        ]
        for icon_name, text in stats:
            if not text:
                continue
            line = QHBoxLayout()
            ic = QLabel()
            ic.setPixmap(theme().pixmap(icon_name, "text_secondary", 20))
            line.addWidget(ic)
            line.addWidget(label(text))
            line.addStretch(1)
            right.addLayout(line)
        open_btn = Button("Open on YouTube", "outline", "external")
        open_btn.clicked.connect(lambda: self.ctx.open_external(channel.url))
        right.addSpacing(10)
        right.addWidget(open_btn, 0, Qt.AlignmentFlag.AlignLeft)
        right.addStretch(1)
        row.addLayout(right, 2)
        layout.addLayout(row)
        layout.addStretch(1)

    # Search ------------------------------------------------------------------
    def _load_search(self) -> None:
        layout = self.panes["search"].layout()
        box = QLineEdit()
        box.setPlaceholderText(f"Search {self.channel.title}…")
        box.setMaximumWidth(520)
        layout.addWidget(box)
        results = QVBoxLayout()
        results.setSpacing(6)
        layout.addLayout(results)
        state = self._pane_state("search")
        state.show_empty("search", "Search this channel", "Each search uses 100 units of your daily API quota.")
        layout.addStretch(1)

        def search() -> None:
            q = box.text().strip()
            if not q:
                return
            clear_layout(results)
            state.show()
            state.show_loading()
            self.run(self.ctx.youtube.search, q, kind="video", channel_id=self.channel.id, on_done=done,
                     on_error=lambda e: self.show_error_state(state, e, search))

        def done(page) -> None:
            state.hide()
            for item in page.items:
                if item.video:
                    results.addWidget(VideoRow(self.ctx, item.video, 240, description=True))
            if not page.items:
                state.show()
                state.show_empty("search", "No results", f"Nothing on this channel matches “{box.text()}”.")

        box.returnPressed.connect(search)

    # Menu --------------------------------------------------------------------
    def _menu(self) -> None:
        channel = self.channel
        if channel is None:
            return
        menu = QMenu(self)
        add_action(menu, "Copy channel link", "link", lambda: self.ctx.copy(channel.url, "Channel link copied"))
        add_action(menu, "Open on YouTube", "external", lambda: self.ctx.open_external(channel.url))
        add_action(menu, "Play latest uploads", "play", lambda: self.run(self.ctx.youtube.channel_videos, channel.id,
                                                                          on_done=lambda p: self.ctx.play_all(p.items)))
        if self.ctx.library.is_following(channel.id):
            add_action(menu, "Unfollow (local)", "close", lambda: self.ctx.library.unfollow(channel.id))
        elif self.ctx.signed_in():
            add_action(menu, "Also follow locally", "plus", lambda: self.ctx.library.follow(channel))
        hidden = channel.id in self.ctx.library.hidden_channel_ids()
        if hidden:
            add_action(menu, "Allow in recommendations", "check", lambda: self.ctx.library.unhide("channel", channel.id))
        else:
            add_action(menu, "Don't recommend this channel", "block",
                       lambda: (self.ctx.library.hide_channel(channel.id, channel.title), self.ctx.recommendations.invalidate(),
                                self.ctx.toast(f"{channel.title} won't appear in your recommendations")))
        menu.exec(self.menu_btn.mapToGlobal(QPoint(0, self.menu_btn.height() + 4)))


class ShortCard(QWidget):
    """Vertical card for Shorts (9:16 crop of the thumbnail)."""

    def __init__(self, ctx, video: Video, parent: QWidget | None = None):
        super().__init__(parent)
        self.ctx = ctx
        self.video = video
        sp = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        sp.setHeightForWidth(True)
        self.setSizePolicy(sp)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self.thumb = Thumbnail(ctx, 14, aspect=9 / 16)
        self.thumb.set_video(video, None, 360)
        self.thumb.clicked.connect(lambda: ctx.play(video))
        layout.addWidget(self.thumb)
        self.title = ClampLabel(video.title, 2, fonts.ui_font(15, QFont.Weight.DemiBold), clickable=True)
        self.title.clicked.connect(lambda: ctx.play(video))
        layout.addWidget(self.title)
        layout.addWidget(label(parsing.format_views(video.view_count), "secondary"))

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self.thumb.heightForWidth(width) + 8 + self.title.heightForWidth(width) + 8 + 20

    def contextMenuEvent(self, event) -> None:
        from novatube.ui.components.menus import video_menu

        video_menu(self.ctx, self.video, self).exec(event.globalPos())
