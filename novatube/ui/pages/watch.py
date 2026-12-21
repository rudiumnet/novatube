"""Watch page: NovaTube player, video information, chapters and the Watch Next / Queue / Related sidebar."""
from __future__ import annotations

import logging

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QFrame, QGraphicsOpacityEffect, QHBoxLayout, QScrollArea, QVBoxLayout, QWidget

from novatube.services.http import NetworkError
from novatube.services.youtube import parsing
from novatube.services.youtube.errors import YouTubeError, friendly_message
from novatube.services.youtube.models import Channel, Video
from novatube.ui.pages.base import BasePage
from novatube.ui.player.chapters import ChapterStrip
from novatube.ui.player.mini_player import MiniPlayerWindow
from novatube.ui.player.player_widget import BUFFERING, ENDED, PAUSED, PLAYING, NovaPlayer
from novatube.ui.player.side_panel import SidePanel
from novatube.ui.player.watch_info import WatchInfo

log = logging.getLogger(__name__)

QWIDGETSIZE_MAX = 16777215
COUNTDOWN = 6


class WatchPage(BasePage):
    title = "Watch"
    route = "watch"

    def __init__(self, ctx, parent: QWidget | None = None):
        super().__init__(ctx, parent)
        self.video: Video | None = None
        self.mini: MiniPlayerWindow | None = None
        self.fullscreen = False
        self.layout_mode = ctx.settings.get("playback.layout", "default")
        self._session: list[Video] = []
        self._watch_next: list[Video] = []
        self._pending_next: tuple[Video, bool] | None = None
        self._deferred: tuple[Video, bool] | None = None
        self._recorded = False
        self._shortcuts_ready = False
        self._dimmed = False

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.theater_slot = QWidget()
        self.theater_layout = QHBoxLayout(self.theater_slot)
        self.theater_layout.setContentsMargins(24, 6, 24, 0)
        self.theater_slot.hide()
        root.addWidget(self.theater_slot)

        self.main = QWidget()
        main = QHBoxLayout(self.main)
        main.setContentsMargins(14, 0, 22, 16)
        main.setSpacing(18)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget()
        body.setObjectName("PageBody")
        self.left = QVBoxLayout(body)
        self.left.setContentsMargins(0, 0, 0, 24)
        self.left.setSpacing(14)
        self.normal_slot = QHBoxLayout()
        self.normal_slot.setContentsMargins(0, 0, 0, 0)
        self.left.addLayout(self.normal_slot)
        self.player = NovaPlayer(ctx)
        self.info = WatchInfo(ctx)
        self.info.position_provider = lambda: self.player.position
        self.left.addWidget(self.info)
        chapter_holder = QWidget()
        ch = QVBoxLayout(chapter_holder)
        ch.setContentsMargins(18, 4, 18, 0)
        self.chapters = ChapterStrip(ctx)
        ch.addWidget(self.chapters)
        self.left.addWidget(chapter_holder)
        self.left.addStretch(1)
        self.scroll.setWidget(body)
        main.addWidget(self.scroll, 1)
        self.side = SidePanel(ctx)
        self.side.setFixedWidth(430)
        main.addWidget(self.side)
        root.addWidget(self.main, 1)

        p = self.player
        p.ended.connect(self._ended)
        p.state_changed.connect(self._state_changed)
        p.position_changed.connect(self._position_changed)
        p.previous_requested.connect(self.play_previous)
        p.next_requested.connect(self.play_next)
        p.theater_requested.connect(self.toggle_theater)
        p.fullscreen_requested.connect(self.toggle_fullscreen)
        p.mini_requested.connect(self.mini_from_page)
        p.expand_requested.connect(self._expand_from_mini)
        p.close_requested.connect(self._close_mini)
        self.info.seek_requested.connect(self._seek_and_play)
        self.info.mini_requested.connect(self.mini_from_page)
        self.chapters.seek_requested.connect(self._seek_and_play)
        self.side.play.connect(lambda v: self._go(v, False))
        self.side.play_queued.connect(lambda v: self._go(v, True))
        self.side.related_requested.connect(self._load_related)
        self.side.up_next.play_now.connect(self._countdown_finished)
        self.side.up_next.cancelled.connect(self._cancel_countdown)
        ctx.queue.changed.connect(self._update_navigation)

        self._countdown = QTimer(self, interval=1000)
        self._countdown.timeout.connect(self._countdown_tick)
        self._countdown_left = 0
        self._progress_timer = QTimer(self, interval=5000)
        self._progress_timer.timeout.connect(self._save_progress)
        self._apply_layout()

    # ------------------------------------------------------------------ routing
    def on_enter(self, params) -> None:
        super().on_enter(params)
        self._ensure_shortcuts()
        video_id = params.get("video_id", "")
        video: Video | None = params.get("video")
        start = params.get("start")
        if self.mini is not None and self.mini.player is not None:
            self._exit_mini()
        if self.video is not None and self.video.id == video_id and self.player.video is not None:
            if start is not None:
                self.player.seek(float(start))
            self._fit_player()
            return
        self.open(video or Video(id=video_id), start=start, from_queue=bool(params.get("from_queue")))

    def on_leave(self) -> None:
        if self.fullscreen:
            self._set_fullscreen(False)
        self._apply_dim(False)
        if self.player.video is None:
            return
        if self.player.is_playing and self.ctx.settings.get("playback.on_leave", "mini") == "mini":
            self._enter_mini()
        elif self.player.is_playing:
            self.player.pause()
        self._save_progress()

    def refresh(self) -> None:
        if self.video is not None:
            self.ctx.youtube.invalidate(f"video:{self.video.id}")
            self._fetch_details(self.video.id)

    def _go(self, video: Video, from_queue: bool) -> None:
        """Play a video from the sidebar or autoplay: through the router when the page is showing."""
        current = self.ctx.router.current
        if current is not None and current.name == "watch":
            self.ctx.play(video, from_queue=from_queue)
        else:
            self.open(video, from_queue=from_queue)

    # ------------------------------------------------------------------ loading
    def open(self, video: Video, start: float | None = None, from_queue: bool = False, remember: bool = True) -> None:
        self._save_progress()
        self._cancel_countdown()
        self._deferred = None
        if remember and self.video is not None and self.video.id != video.id:
            self._session.append(self.video)
            del self._session[:-50]
        self.video = video
        self._recorded = False
        self.next_generation()
        if start is None and self.ctx.settings.get("playback.resume", True):
            start = self.ctx.library.resume_position(video.id)
            if start:
                self.ctx.toast(f"Resuming at {parsing.format_duration(start)}", "info", "Start over",
                               lambda: self.player.seek(0))
        self.ctx.queue.set_current(video.id)
        self.info.set_video(video)
        chapters = parsing.parse_chapters(video.description, video.duration) if video.detailed else []
        self.chapters.set_chapters(video, chapters)
        self.player.set_chapters(chapters)
        self.player.load(video, float(start or 0.0), autoplay=self._player_visible())
        if not self._player_visible():
            self._deferred = (video, from_queue)
        self.side.current_id = video.id
        self.side.set_loading()
        self.scroll.verticalScrollBar().setValue(0)
        if self.mini is not None:
            self.mini.set_title(video.title)
        self._update_navigation()
        self._fetch_details(video.id)

    def _fetch_details(self, video_id: str) -> None:
        self.run(self.ctx.youtube.video, video_id, on_done=self._details, on_error=self._details_failed)

    def _details(self, detail: Video) -> None:
        if self.video is None or detail.id != self.video.id:
            return
        detail.source = self.video.source
        self.video = detail
        self.info.set_video(detail)
        self.player.update_video(detail)
        chapters = parsing.parse_chapters(detail.description, detail.duration)
        self.chapters.set_chapters(detail, chapters)
        self.player.set_chapters(chapters)
        if self.mini is not None:
            self.mini.set_title(detail.title)
        self._record()
        self.run(self.ctx.youtube.channel, detail.channel_id, on_done=self._channel_loaded, on_error=lambda _e: None)
        self.run(self._compute_next, detail, on_done=self._next_loaded,
                 on_error=lambda exc: self.side.set_watch_next_error(friendly_message(exc)))
        if self.side.stack.currentIndex() == 2:
            self._load_related()

    def _details_failed(self, exc: BaseException) -> None:
        log.info("Video details unavailable: %s", exc)
        if self.video is not None and not self.video.title:
            self.info.set_video(Video(id=self.video.id, title="YouTube video", channel_title=""))
        upcoming = self.ctx.queue.upcoming()
        self._watch_next = upcoming
        if upcoming:
            self.side.set_watch_next(upcoming)
        else:
            self.side.set_watch_next_error(friendly_message(exc))
        self._update_navigation()

    def _channel_loaded(self, channel: Channel) -> None:
        if self.video is not None and channel.id == self.video.channel_id:
            self.info.set_channel(channel)

    def _compute_next(self, video: Video) -> list[Video]:
        """Up-next candidates: queue, then the channel's latest uploads mixed with your For You feed."""
        channel_items: list[Video] = []
        feed: list[Video] = []
        try:
            channel_items = self.ctx.youtube.channel_videos(video.channel_id).items[:12]
        except (YouTubeError, NetworkError) as exc:
            log.info("Channel uploads unavailable: %s", exc)
        try:
            feed = self.ctx.recommendations.build().videos[:40]
        except (YouTubeError, NetworkError) as exc:
            log.info("Feed unavailable for watch next: %s", exc)
        progress = self.ctx.library.repos.history.positions([v.id for v in channel_items + feed])
        hidden_v, hidden_c = self.ctx.library.hidden_video_ids(), self.ctx.library.hidden_channel_ids()
        result: list[Video] = []
        seen = {video.id}
        for a, b in _zip_longest(channel_items, feed):
            for candidate in (a, b):
                if candidate is None or candidate.id in seen or candidate.id in hidden_v or candidate.channel_id in hidden_c:
                    continue
                state = progress.get(candidate.id)
                if state and state[2]:
                    continue
                seen.add(candidate.id)
                result.append(candidate)
        return result[:24]

    def _next_loaded(self, videos: list[Video]) -> None:
        upcoming = [v for v in self.ctx.queue.upcoming() if self.video is None or v.id != self.video.id]
        ids = {v.id for v in upcoming}
        self._watch_next = upcoming + [v for v in videos if v.id not in ids]
        self.side.set_watch_next(self._watch_next)
        self._update_navigation()

    def _load_related(self) -> None:
        if self.video is None:
            return
        video = self.video
        if not self.ctx.settings.get("search.related_via_search", True) and not self.ctx.demo:
            self.side.set_related_state("offer", "Related videos come from a YouTube search (100 API units).",
                                        lambda: self._fetch_related(video))
            return
        self._fetch_related(video)

    def _fetch_related(self, video: Video) -> None:
        self.side.set_related_state("loading")
        self.run(self.ctx.youtube.related, video, on_done=lambda vids: self.side.set_related(video.id, vids),
                 on_error=lambda exc: self.side.set_related_state("error", friendly_message(exc), self._load_related))

    def _record(self) -> None:
        if not self._recorded and self.video is not None:
            self._recorded = True
            self.ctx.library.record_view(self.video)

    # ------------------------------------------------------------------ playback events
    def _state_changed(self, state: int) -> None:
        if state == PLAYING:
            self._progress_timer.start()
            if not self._recorded and self.video is not None and self.video.title:
                self._record()
        elif state in (PAUSED, ENDED):
            self._progress_timer.stop()
            self._save_progress()
        self._apply_dim(state in (PLAYING, BUFFERING))

    def _position_changed(self, position: float, _duration: float) -> None:
        self.chapters.update_position(position)

    def _save_progress(self) -> None:
        video = self.player.video
        if video is not None and self.player.position > 0:
            self.ctx.library.save_progress(video.id, self.player.position, self.player.duration or video.duration)

    def _seek_and_play(self, seconds: float) -> None:
        self.player.seek(seconds)
        if not self.player.is_playing:
            self.player.play()

    def _ended(self) -> None:
        self._save_progress()
        s = self.ctx.settings
        if s.get("playback.loop"):
            self.player.seek(0)
            self.player.play()
            return
        if not s.get("playback.autoplay_next", True):
            return
        nxt = self._next_candidate()
        if nxt is None:
            return
        self._pending_next = nxt
        self._countdown_left = COUNTDOWN
        self.side.up_next.show_for(nxt[0], self._countdown_left)
        self.side.show_tab(0)
        self._countdown.start()

    def _countdown_tick(self) -> None:
        self._countdown_left -= 1
        self.side.up_next.set_remaining(self._countdown_left)
        if self._countdown_left <= 0:
            self._countdown_finished()

    def _countdown_finished(self) -> None:
        self._countdown.stop()
        self.side.up_next.hide()
        pending, self._pending_next = self._pending_next, None
        if pending is None:
            return
        video, from_queue = pending
        if from_queue:
            self.ctx.queue.advance()
        self._go(video, from_queue)

    def _cancel_countdown(self) -> None:
        self._countdown.stop()
        self._pending_next = None
        self.side.up_next.hide()

    def _next_candidate(self) -> tuple[Video, bool] | None:
        queued = self.ctx.queue.peek_next()
        if queued is not None:
            return queued, True
        for video in self._watch_next:
            if self.video is None or video.id != self.video.id:
                return video, False
        return None

    def play_next(self) -> None:
        self._cancel_countdown()
        nxt = self._next_candidate()
        if nxt is None:
            self.ctx.toast("Nothing up next — add videos to your queue.")
            return
        video, from_queue = nxt
        if from_queue:
            self.ctx.queue.advance()
        self._go(video, from_queue)

    def play_previous(self) -> None:
        if self.player.position > 5:
            self.player.seek(0)
            return
        previous = self.ctx.queue.peek_previous() if self.ctx.queue.index > 0 else None
        if previous is not None:
            self.ctx.queue.back()
            self.open(previous, from_queue=True, remember=False)
        elif self._session:
            self.open(self._session.pop(), remember=False)
        else:
            self.player.seek(0)

    def _update_navigation(self) -> None:
        has_next = self.ctx.queue.peek_next() is not None or any(
            self.video is None or v.id != self.video.id for v in self._watch_next)
        has_previous = True  # "previous" restarts the current video when nothing came before it
        self.player.set_navigation(has_previous, has_next)

    # ------------------------------------------------------------------ visibility / autoplay rules
    def _player_visible(self) -> bool:
        """YouTube RMF: automatic playback only while the player is visible on screen."""
        if self.mini is not None and self.mini.player is not None:
            return self.mini.isVisible() and not self.mini.isMinimized()
        win = self.window()
        if win is None or win is self or not win.isVisible() or win.isMinimized():
            return win is self
        current = self.ctx.router.current
        return current is not None and current.name == "watch"

    def window_state_changed(self) -> None:
        win = self.window()
        if win is not None and win.isMinimized():
            in_mini = self.mini is not None and self.mini.player is not None
            if self.ctx.settings.get("playback.pause_on_minimize") and not in_mini and self.player.is_playing:
                self.player.pause()
        elif self._deferred is not None and self._player_visible():
            self._deferred = None
            self.player.play()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._deferred is not None and self._player_visible():
            self._deferred = None
            QTimer.singleShot(200, self.player.play)

    # ------------------------------------------------------------------ layout modes
    def toggle_theater(self) -> None:
        if self.fullscreen:
            self._set_fullscreen(False)
        self.layout_mode = "default" if self.layout_mode == "theater" else "theater"
        self.ctx.settings.set("playback.layout", self.layout_mode)
        self._apply_layout()

    def toggle_fullscreen(self) -> None:
        if self.mini is not None and self.mini.player is not None:
            self._expand_from_mini()
            QTimer.singleShot(50, lambda: self._set_fullscreen(True))
            return
        self._set_fullscreen(not self.fullscreen)

    def _set_fullscreen(self, on: bool) -> None:
        if on == self.fullscreen:
            return
        self.fullscreen = on
        win = self.window()
        if hasattr(win, "set_immersive"):
            win.set_immersive(on)
        self._apply_layout()
        self._refresh_shortcuts()

    def _apply_layout(self) -> None:
        if self.mini is not None and self.mini.player is not None:
            return
        player = self.player
        _unfix(player)
        if self.fullscreen:
            self.theater_layout.setContentsMargins(0, 0, 0, 0)
            self.theater_layout.addWidget(player)
            self.theater_slot.show()
            self.main.hide()
            player.set_mode("fullscreen")
            self.layout().setStretch(0, 1)
            self.layout().setStretch(1, 0)
        elif self.layout_mode == "theater":
            self.theater_layout.setContentsMargins(24, 6, 24, 0)
            self.theater_layout.addWidget(player)
            self.theater_slot.show()
            self.main.show()
            player.set_mode("theater")
            self.layout().setStretch(0, 0)
            self.layout().setStretch(1, 1)
        else:
            self.normal_slot.addWidget(player)
            self.theater_slot.hide()
            self.main.show()
            player.set_mode("normal")
            self.layout().setStretch(0, 0)
            self.layout().setStretch(1, 1)
        player.show()
        QTimer.singleShot(0, self._fit_player)

    def _fit_player(self) -> None:
        if self.fullscreen or (self.mini is not None and self.mini.player is not None):
            return
        player = self.player
        if self.layout_mode == "theater":
            avail_w = self.width() - 48
            max_h = max(320, int(self.height() * 0.72))
        else:
            avail_w = self.scroll.viewport().width()
            max_h = max(320, self.height() - 70)
        h = player.heightForWidth(avail_w)
        w = avail_w
        if h > max_h:
            h = max_h
            w = min(avail_w, player.width_for_height(max_h))
        player.setFixedSize(max(300, w), max(240, h))
        if self.layout_mode == "theater":
            self.theater_slot.setFixedHeight(player.height() + 6)
        else:
            self.theater_slot.setMinimumHeight(0)
            self.theater_slot.setMaximumHeight(QWIDGETSIZE_MAX)
        self.side.setFixedWidth(430 if self.width() >= 1250 else 360)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit_player()

    # ------------------------------------------------------------------ mini player
    def mini_from_page(self) -> None:
        """Mini-player button on the watch page: keep playing in PiP and go back to browsing."""
        if self.player.video is None:
            return
        self._enter_mini()
        router = self.ctx.router
        if router.current is not None and router.current.name == "watch":
            if router.can_go_back():
                router.back()
            else:
                router.navigate("home")

    def _enter_mini(self) -> None:
        if self.player.video is None or (self.mini is not None and self.mini.player is not None):
            return
        if self.fullscreen:
            self._set_fullscreen(False)
        if self.mini is None:
            self.mini = MiniPlayerWindow()
            self.mini.expand_requested.connect(self._expand_from_mini)
            self.mini.close_requested.connect(self._close_mini)
            win = self.window()
            if hasattr(win, "shortcuts"):
                win.shortcuts.windows.append(self.mini)
        _unfix(self.player)
        self.mini.attach(self.player, self.video.title if self.video else "")
        self._refresh_shortcuts()

    def _exit_mini(self) -> None:
        if self.mini is None or self.mini.player is None:
            return
        self.mini.detach()
        self._apply_layout()
        self._refresh_shortcuts()

    def _expand_from_mini(self) -> None:
        current = self.ctx.router.current
        if current is not None and current.name == "watch":
            self._exit_mini()
        elif self.video is not None:
            self.ctx.router.navigate("watch", video_id=self.video.id, video=self.video, start=None, from_queue=False)

    def _close_mini(self) -> None:
        self.player.pause()
        self._save_progress()
        self._exit_mini()

    # ------------------------------------------------------------------ dim interface
    def _apply_dim(self, on: bool) -> None:
        on = on and bool(self.ctx.settings.get("playback.dim_ui")) and not self.fullscreen
        current = self.ctx.router.current
        on = on and current is not None and current.name == "watch"
        if on == self._dimmed:
            return
        self._dimmed = on
        win = self.window()
        for name in ("top_bar", "sidebar"):
            widget = getattr(win, name, None)
            if widget is None:
                continue
            if on:
                effect = QGraphicsOpacityEffect(widget)
                effect.setOpacity(0.35)
                widget.setGraphicsEffect(effect)
            else:
                widget.setGraphicsEffect(None)

    # ------------------------------------------------------------------ shortcuts
    def _ensure_shortcuts(self) -> None:
        if self._shortcuts_ready:
            return
        win = self.window()
        sc = getattr(win, "shortcuts", None)
        if sc is None:
            return
        self._shortcuts_ready = True
        p = self.player
        sc.register("player.play_pause", p.toggle_play)
        sc.register("player.play_pause_alt", p.toggle_play)
        sc.register("player.seek_back", lambda: p.seek_relative(-5))
        sc.register("player.seek_forward", lambda: p.seek_relative(5))
        sc.register("player.seek_back_long", lambda: p.seek_relative(-10))
        sc.register("player.seek_forward_long", lambda: p.seek_relative(10))
        sc.register("player.volume_up", lambda: p.change_volume(5))
        sc.register("player.volume_down", lambda: p.change_volume(-5))
        sc.register("player.mute", p.toggle_mute)
        sc.register("player.fullscreen", self.toggle_fullscreen)
        sc.register("player.theater", self.toggle_theater)
        sc.register("player.mini", lambda: self._expand_from_mini() if (self.mini and self.mini.player) else self.mini_from_page())
        sc.register("player.captions", p.toggle_captions)
        sc.register("player.next", self.play_next)
        sc.register("player.previous", self.play_previous)
        sc.register("player.speed_up", lambda: p.speed_step(1))
        sc.register("player.speed_down", lambda: p.speed_step(-1))
        sc.register("escape", lambda: self._set_fullscreen(False) if self.fullscreen else None)
        sc.digit_seek = p.seek_fraction
        sc.player_active = self._player_active
        sc.escape_active = lambda: self.fullscreen

    def _refresh_shortcuts(self) -> None:
        sc = getattr(self.window(), "shortcuts", None)
        if sc is not None:
            sc.refresh_scope()

    def _player_active(self) -> bool:
        if self.player.video is None:
            return False
        if self.mini is not None and self.mini.player is not None and self.mini.isVisible():
            return True
        current = self.ctx.router.current
        return current is not None and current.name == "watch"

    def shutdown(self) -> None:
        self._save_progress()
        self.player.visualizer.stop()
        if self.mini is not None:
            if self.mini.player is not None:
                self._exit_mini()
            self.mini.hide()
        if self.player.engine is not None:
            # Stop playback but don't delete the web view by hand: Qt WebEngine must tear pages down
            # together with its profile at application exit (manual deletion crashes on exit).
            self.player.engine.call("clear")
            self.player.engine.stop()


def _unfix(widget: QWidget) -> None:
    widget.setMinimumSize(0, 0)
    widget.setMaximumSize(QWIDGETSIZE_MAX, QWIDGETSIZE_MAX)


def _zip_longest(a: list, b: list):
    for i in range(max(len(a), len(b))):
        yield (a[i] if i < len(a) else None, b[i] if i < len(b) else None)
