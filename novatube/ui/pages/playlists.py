"""Playlists overview, playlist detail (local or YouTube) and Watch Later."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QMessageBox, QVBoxLayout, QWidget

from novatube.services.youtube import parsing
from novatube.services.youtube.models import Page, Playlist, Video
from novatube.ui.components.cards import PlaylistCard, VideoRow, playlist_card
from novatube.ui.components.common import (
    Button, ClampLabel, SectionHeader, StateView, clear_layout, label,
)
from novatube.ui.components.grid import GridWidget
from novatube.ui.components.thumbnail import Thumbnail
from novatube.ui.dialogs.playlist_dialogs import PlaylistEditDialog
from novatube.ui.pages.base import ScrollPage
from novatube.ui.themes import fonts


def confirm(parent: QWidget, title: str, text: str) -> bool:
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setText(text)
    box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel)
    box.setDefaultButton(QMessageBox.StandardButton.Cancel)
    return box.exec() == QMessageBox.StandardButton.Yes


class PlaylistsPage(ScrollPage):
    title = "Playlists"
    route = "playlists"

    def __init__(self, ctx, parent: QWidget | None = None):
        super().__init__(ctx, parent, spacing=18)
        title = QLabel("Playlists")
        title.setFont(fonts.display_font(32))
        self.content.addWidget(title)
        local = SectionHeader("On this PC", "NovaTube playlists, stored locally")
        new = Button("New playlist", "primary", "plus", size="sm")
        new.clicked.connect(self._new)
        local.add_action(new)
        self.content.addWidget(local)
        self.local_grid = GridWidget()
        self.content.addWidget(self.local_grid)
        yt = SectionHeader("YouTube", "Playlists on your Google account")
        self.yt_new = Button("New on YouTube", "outline", "plus", size="sm")
        self.yt_new.setToolTip("Creates a private playlist on your YouTube account (50 API units)")
        self.yt_new.clicked.connect(self._new_youtube)
        yt.add_action(self.yt_new)
        self.content.addWidget(yt)
        self.yt_state = StateView(min_height=200)
        self.content.addWidget(self.yt_state)
        self.yt_grid = GridWidget()
        self.content.addWidget(self.yt_grid)
        self.content.addStretch(1)
        ctx.library.playlists_changed.connect(lambda pid: pid == -1 and self._fill_local())
        ctx.account.state_changed.connect(self._load_youtube)
        for grid in (self.local_grid, self.yt_grid):
            grid.set_density(ctx.settings.get("interface.card_density"))

    def on_enter(self, params) -> None:
        super().on_enter(params)
        self._fill_local()
        self._load_youtube()

    def refresh(self) -> None:
        self.ctx.youtube.invalidate("mine:playlists:")
        self.on_enter({})

    def _fill_local(self) -> None:
        self.local_grid.clear()
        for pl in self.ctx.library.playlists():
            icon = "clock" if pl.is_watch_later else "playlists"
            subtitle = "Watch Later" if pl.is_watch_later else (pl.description or "Local playlist")
            card = PlaylistCard(self.ctx, pl.name, f"{pl.item_count} videos · {subtitle}",
                                pl.thumbnails[0] if pl.thumbnails else "", pl.item_count,
                                (lambda p=pl: self.ctx.router.navigate("watch_later") if p.is_watch_later
                                 else self.ctx.router.navigate("playlist", source="local", playlist_id=p.id)),
                                seed=f"local-{pl.id}", icon_name=icon)
            self.local_grid.add(card)

    def _load_youtube(self) -> None:
        self.yt_grid.clear()
        self.yt_new.setVisible(self.ctx.signed_in())
        if not self.ctx.signed_in():
            self.yt_state.show_empty("login", "Your YouTube playlists",
                                     "Sign in with Google to browse and edit the playlists on your YouTube account.",
                                     "Sign in with Google", lambda: self.ctx.require_sign_in("Sign in to see your YouTube playlists."))
            self.yt_state.show()
            return
        self.yt_state.show_loading()
        self.yt_state.show()

        def done(page: Page[Playlist]) -> None:
            self.yt_state.hide()
            for playlist in page.items:
                self.yt_grid.add(playlist_card(self.ctx, playlist, mine=True))
            if not page.items:
                self.yt_state.show_empty("playlists", "No YouTube playlists yet")
                self.yt_state.show()

        self.run(self.ctx.youtube.my_playlists, on_done=done,
                 on_error=lambda e: self.show_error_state(self.yt_state, e, self._load_youtube))

    def _new(self) -> None:
        dlg = PlaylistEditDialog("New playlist", parent=self.window())
        if dlg.exec():
            name, desc = dlg.values()
            pid = self.ctx.library.create_playlist(name, desc)
            self.ctx.toast(f"Created “{name}”")
            self.ctx.router.navigate("playlist", source="local", playlist_id=pid)

    def _new_youtube(self) -> None:
        dlg = PlaylistEditDialog("New YouTube playlist", parent=self.window())
        if dlg.exec():
            name, desc = dlg.values()
            self.run(self.ctx.youtube.create_playlist, name, desc, "private",
                     on_done=lambda pl: (self.ctx.toast(f"Created “{pl.title}” on YouTube (private)"), self._load_youtube()))


class PlaylistPage(ScrollPage):
    """Detail view. params: source ("local" | "youtube"), playlist_id, mine."""

    title = "Playlist"
    route = "playlist"

    def __init__(self, ctx, parent: QWidget | None = None):
        super().__init__(ctx, parent, spacing=18)
        self.source = "local"
        self.playlist_id = None
        self.mine = False
        self.videos: list[Video] = []
        self._token = ""
        header = QHBoxLayout()
        header.setSpacing(24)
        self.cover = Thumbnail(ctx, 16)
        self.cover.setFixedSize(400, 225)
        header.addWidget(self.cover)
        info = QVBoxLayout()
        info.setSpacing(6)
        self.kind = label("", "accent")
        info.addWidget(self.kind)
        self.name = QLabel()
        self.name.setFont(fonts.display_font(32))
        self.name.setWordWrap(True)
        info.addWidget(self.name)
        self.meta = label("", "secondary")
        info.addWidget(self.meta)
        self.description = ClampLabel("", 3, fonts.ui_font(15), role="text_secondary")
        info.addWidget(self.description)
        info.addStretch(1)
        self.actions = QHBoxLayout()
        self.actions.setSpacing(10)
        self.play_btn = Button("Play all", "primary", "play")
        self.play_btn.clicked.connect(lambda: self.ctx.play_all(self.videos))
        self.shuffle_btn = Button("Shuffle", "outline", "shuffle")
        self.shuffle_btn.clicked.connect(lambda: self.ctx.play_all(self.videos, shuffle=True))
        self.queue_btn = Button("Add to queue", "outline", "queue-add")
        self.queue_btn.clicked.connect(lambda: self.ctx.toast(f"Added {self.ctx.queue.add_many(self.videos)} videos to the queue"))
        self.edit_btn = Button("Rename", "ghost", "edit")
        self.edit_btn.clicked.connect(self._rename)
        self.clear_btn = Button("Clear", "ghost", "trash")
        self.clear_btn.clicked.connect(self._clear)
        self.delete_btn = Button("Delete", "danger", "trash")
        self.delete_btn.clicked.connect(self._delete)
        self.open_btn = Button("Open on YouTube", "ghost", "external")
        self.open_btn.clicked.connect(lambda: self.ctx.open_external(f"https://www.youtube.com/playlist?list={self.playlist_id}"))
        for b in (self.play_btn, self.shuffle_btn, self.queue_btn, self.edit_btn, self.clear_btn, self.delete_btn, self.open_btn):
            self.actions.addWidget(b)
        self.actions.addStretch(1)
        info.addLayout(self.actions)
        header.addLayout(info, 1)
        self.content.addLayout(header)
        self.state = StateView()
        self.content.addWidget(self.state)
        self.list = QVBoxLayout()
        self.list.setSpacing(4)
        self.content.addLayout(self.list)
        self.more = Button("Load more", "outline", "chevron-down")
        self.more.clicked.connect(lambda: self._load_youtube(append=True))
        self.content.addWidget(self.more, 0, Qt.AlignmentFlag.AlignHCenter)
        self.content.addStretch(1)
        ctx.library.playlists_changed.connect(self._local_changed)

    def on_enter(self, params) -> None:
        super().on_enter(params)
        self.source = params.get("source", "local")
        self.playlist_id = params.get("playlist_id")
        self.mine = bool(params.get("mine"))
        self.load()

    def refresh(self) -> None:
        if self.source == "youtube":
            self.ctx.youtube.invalidate(f"plitems:{self.playlist_id}:")
            self.ctx.youtube.invalidate(f"mine:plitems:{self.playlist_id}:")
        self.load()

    def load(self) -> None:
        self.next_generation()
        clear_layout(self.list)
        self.videos = []
        local = self.source == "local"
        for b in (self.edit_btn, self.clear_btn, self.delete_btn):
            b.setVisible(local)
        self.open_btn.setVisible(not local)
        self.more.hide()
        if local:
            self._load_local()
        else:
            self._load_youtube(append=False)

    # ------------------------------------------------------------------ local
    def _load_local(self) -> None:
        pl = self.ctx.library.playlist(int(self.playlist_id))
        if pl is None:
            self.state.show_empty("playlists", "Playlist not found", "It may have been deleted.")
            self.state.show()
            return
        self.kind.setText("WATCH LATER · ON THIS PC" if pl.is_watch_later else "PLAYLIST · ON THIS PC")
        self.name.setText(pl.name)
        self.meta.setText(f"{pl.item_count} videos · updated {parsing.relative_time(_iso(pl.updated_at))}")
        self.description.setText(pl.description)
        self.delete_btn.setVisible(not pl.is_watch_later)
        self.edit_btn.setVisible(not pl.is_watch_later)
        self.videos = self.ctx.library.playlist_videos(pl.id)
        self.cover.set_url(self.videos[0].thumbnail(640) if self.videos else "", f"local-{pl.id}")
        self._render(removable=True)

    def _local_changed(self, pid: int) -> None:
        if self.source == "local" and self.playlist_id is not None and pid == int(self.playlist_id) and self.isVisible():
            self.load()

    # ------------------------------------------------------------------ youtube
    def _load_youtube(self, append: bool) -> None:
        if not append:
            self._token = ""
            self.state.show_loading()
            self.state.show()
            self.kind.setText("YOUR YOUTUBE PLAYLIST" if self.mine else "YOUTUBE PLAYLIST")
            self.run(self.ctx.youtube.playlist, self.playlist_id, on_done=self._meta, on_error=lambda _e: None)
        self.more.setEnabled(False)
        self.run(self.ctx.youtube.playlist_videos, self.playlist_id, self._token, 50, self.mine,
                 on_done=lambda page: self._page(page, append),
                 on_error=lambda e: self.show_error_state(self.state, e, lambda: self._load_youtube(False)))

    def _meta(self, playlist: Playlist) -> None:
        self.name.setText(playlist.title)
        parts = [playlist.channel_title, f"{playlist.item_count} videos" if playlist.item_count is not None else "",
                 playlist.privacy.capitalize() if playlist.privacy else ""]
        self.meta.setText(" · ".join(p for p in parts if p))
        self.description.setText(playlist.description)
        self.cover.set_url(playlist.thumbnail(640), playlist.id)

    def _page(self, page: Page[Video], append: bool) -> None:
        self.state.hide()
        self.more.setEnabled(True)
        start = len(self.videos)
        self.videos.extend(page.items)
        if not append and page.items and not self.name.text():
            self.name.setText("Playlist")
        self._render(removable=self.mine, start=start)
        self._token = page.next_page_token
        self.more.setVisible(page.has_more)

    # ------------------------------------------------------------------ list
    def _render(self, removable: bool, start: int = 0) -> None:
        if start == 0:
            clear_layout(self.list)
        if not self.videos:
            self.state.show_empty("playlists", "This playlist is empty",
                                  "Use “Save to playlist” or “Save to Watch Later” from any video's menu.")
            self.state.show()
            self.play_btn.setEnabled(False)
            return
        self.state.hide()
        self.play_btn.setEnabled(True)
        progress = self.ctx.library.progress_map([v.id for v in self.videos[start:]])
        local = self.source == "local"
        for index, video in enumerate(self.videos[start:], start=start):
            extra = []
            if local:
                pid = int(self.playlist_id)
                extra = [("Move to top", "chevron-up", lambda v=video: self.ctx.library.move_in_playlist(pid, v.id, 0)),
                         ("Move up", "chevron-up", lambda v=video, i=index: self.ctx.library.move_in_playlist(pid, v.id, max(0, i - 1))),
                         ("Move down", "chevron-down", lambda v=video, i=index: self.ctx.library.move_in_playlist(pid, v.id, i + 1))]
            row = VideoRow(self.ctx, video, 200, index=index + 1, progress=progress.get(video.id), removable=removable,
                           remove_tooltip="Remove from playlist", extra_menu=extra,
                           on_play=lambda v, i=index: self.ctx.play_all(self.videos, i))
            row.removed.connect(self._remove)
            self.list.addWidget(row)

    def _remove(self, video: Video) -> None:
        if self.source == "local":
            pid = int(self.playlist_id)
            self.ctx.library.remove_from_playlist(pid, video.id)
            self.ctx.toast("Removed from playlist", action_text="Undo",
                           action=lambda: self.ctx.library.add_to_playlist(pid, video))
            return
        if not confirm(self.window(), "Remove from YouTube playlist",
                       f"Remove “{video.title}” from this playlist on your YouTube account?"):
            return
        self.run(self.ctx.youtube.remove_from_playlist, self.playlist_id, video.id, video.playlist_item_id,
                 on_done=lambda _r: (self.ctx.toast("Removed from your YouTube playlist"), self.refresh()))

    def _rename(self) -> None:
        pl = self.ctx.library.playlist(int(self.playlist_id))
        if pl is None:
            return
        dlg = PlaylistEditDialog("Edit playlist", pl.name, pl.description, self.window())
        if dlg.exec():
            name, desc = dlg.values()
            self.ctx.library.rename_playlist(pl.id, name, desc)
            self.load()

    def _clear(self) -> None:
        if confirm(self.window(), "Clear playlist", "Remove every video from this playlist?"):
            self.ctx.library.clear_playlist(int(self.playlist_id))
            self.load()

    def _delete(self) -> None:
        pl = self.ctx.library.playlist(int(self.playlist_id))
        if pl and confirm(self.window(), "Delete playlist", f"Delete “{pl.name}”? This can't be undone."):
            self.ctx.library.delete_playlist(pl.id)
            self.ctx.toast(f"Deleted “{pl.name}”")
            self.ctx.router.navigate("playlists")


class WatchLaterPage(PlaylistPage):
    title = "Watch Later"
    route = "watch_later"

    def on_enter(self, params) -> None:
        super().on_enter({"source": "local", "playlist_id": self.ctx.library.watch_later_id})


def _iso(ts: float) -> str:
    from datetime import datetime, timezone

    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()
