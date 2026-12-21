"""NovaPlayer: the framed video surface, quick-tools rail and control dock.

The YouTube player occupies the video surface only. Every NovaTube control sits beside or
below it, never on top of it (YouTube's embedded-player rules forbid overlays). Controls only
drive documented IFrame API functions: play/pause, seek, volume, mute, playback rate, and
caption preferences through documented player parameters.
"""
from __future__ import annotations

import logging

from PySide6.QtCore import QEvent, QObject, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QLinearGradient, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QHBoxLayout, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget

from novatube.services.playback.visualizer import AudioVisualizer, availability
from novatube.services.youtube.models import Chapter, Video
from novatube.ui.components.common import Button, label
from novatube.ui.player.dock import ControlDock, QuickToolsRail
from novatube.ui.player.popovers import AudioPopover, EnhancePopover, PlayerSettingsPopover
from novatube.ui.themes import icons
from novatube.ui.themes.theme_manager import theme

log = logging.getLogger(__name__)

UNSTARTED, ENDED, PLAYING, PAUSED, BUFFERING, CUED = -1, 0, 1, 2, 3, 5
DEFAULT_RATES = [0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0]

ERRORS = {
    2: "This video ID isn't valid.",
    5: "The video can't be played in this player (HTML5 player error).",
    100: "This video is private, removed or unavailable.",
    101: "The owner doesn't allow this video to be played outside YouTube.",
    150: "The owner doesn't allow this video to be played outside YouTube.",
    152: "This video can't be played in embedded players.",
    153: "YouTube rejected the player configuration (missing client identification).",
}


class MessagePanel(QWidget):
    """Shown *instead of* the video surface for idle/error states (never layered over it)."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.addStretch(1)
        self.icon = label()
        self.icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.icon)
        self.title = label("", "h3")
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title.setStyleSheet("color: white;")
        layout.addWidget(self.title)
        self.text = label("", wrap=True)
        self.text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.text.setStyleSheet("color: #A5A7AF;")
        layout.addWidget(self.text)
        row = QHBoxLayout()
        row.addStretch(1)
        self.primary = Button("", "primary")
        self.secondary = Button("", "outline")
        self.secondary.setStyleSheet("QPushButton { color: white; border-color: rgba(255,255,255,0.4); background: transparent; }")
        row.addWidget(self.primary)
        row.addWidget(self.secondary)
        row.addStretch(1)
        layout.addLayout(row)
        layout.addStretch(1)
        self._actions = [None, None]
        self.primary.clicked.connect(lambda: self._actions[0] and self._actions[0]())
        self.secondary.clicked.connect(lambda: self._actions[1] and self._actions[1]())

    def configure(self, title: str, text: str, icon: str = "", primary: tuple[str, object] | None = None,
                  secondary: tuple[str, object] | None = None) -> None:
        if icon:
            self.icon.setPixmap(icons.pixmap(icon, "#FF3B45", 44, 2.0, 1.7))
        else:
            self.icon.setPixmap(icons.logo_pixmap(64))
        self.title.setText(title)
        self.text.setText(text)
        self.text.setVisible(bool(text))
        for button, spec, i in ((self.primary, primary, 0), (self.secondary, secondary, 1)):
            button.setVisible(spec is not None)
            if spec:
                button.setText(spec[0])
                self._actions[i] = spec[1]

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        grad = QLinearGradient(0, 0, self.width(), self.height())
        grad.setColorAt(0, QColor("#0B0B0E"))
        grad.setColorAt(1, QColor("#17090B"))
        p.setBrush(grad)
        p.drawRoundedRect(QRectF(self.rect()), 14, 14)


class NovaPlayer(QWidget):
    state_changed = Signal(int)
    position_changed = Signal(float, float)
    ended = Signal()
    failed = Signal(int, str)
    previous_requested = Signal()
    next_requested = Signal()
    theater_requested = Signal()
    fullscreen_requested = Signal()
    mini_requested = Signal()
    expand_requested = Signal()
    close_requested = Signal()

    def __init__(self, ctx, parent: QWidget | None = None):
        super().__init__(parent)
        self.ctx = ctx
        s = ctx.settings
        self.mode = "normal"
        self.video: Video | None = None
        self.position = 0.0
        self.duration = 0.0
        self.buffered = 0.0
        self.state = UNSTARTED
        self.volume = int(s.get("playback.volume", 80))
        self.muted = bool(s.get("playback.muted", False))
        self.rate = float(s.get("playback.speed", 1.0))
        self.captions = bool(s.get("playback.captions", False))
        self.rates = list(DEFAULT_RATES)
        self.chapters: list[Chapter] = []
        self.engine = None
        self._pending_seek: float | None = None
        self._ambient: tuple[QColor, QColor] | None = None
        self._controls_hidden = False
        self._cursor_hidden = False
        self._filtered: set[int] = set()
        self._api_failed = False
        sp = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        sp.setHeightForWidth(True)
        self.setSizePolicy(sp)

        self.outer = QVBoxLayout(self)
        self.outer.setContentsMargins(18, 18, 18, 18)
        self.outer.setSpacing(0)
        self.body = QVBoxLayout()
        self.body.setContentsMargins(10, 10, 10, 4)
        self.body.setSpacing(6)
        top = QHBoxLayout()
        top.setSpacing(10)
        self.rail = QuickToolsRail()
        top.addWidget(self.rail, 0, Qt.AlignmentFlag.AlignTop)
        self.surface = QStackedWidget()
        self.surface.setMinimumSize(200, 200)  # YouTube RMF: viewport at least 200x200
        self.message = MessagePanel()
        self.surface.addWidget(self.message)
        top.addWidget(self.surface, 1)
        self.body.addLayout(top, 1)
        self.dock = ControlDock()
        self.body.addWidget(self.dock)
        self.outer.addLayout(self.body)
        self.message.configure("NovaTube Player", "Pick a video to start watching.")

        d = self.dock
        d.play_clicked.connect(self.toggle_play)
        d.previous_clicked.connect(self.previous_requested)
        d.next_clicked.connect(self.next_requested)
        d.seek_requested.connect(lambda t: self.seek(t))
        d.volume_changed.connect(self.set_volume)
        d.mute_toggled.connect(self.toggle_mute)
        d.settings_clicked.connect(lambda: PlayerSettingsPopover(self, self.window()).show_at(d.settings, "top-right"))
        d.mini_clicked.connect(self.mini_requested)
        d.theater_clicked.connect(self.theater_requested)
        d.fullscreen_clicked.connect(self.fullscreen_requested)
        d.expand_clicked.connect(self.expand_requested)
        d.close_clicked.connect(self.close_requested)
        d.volume.set_state(self.volume, self.muted)
        self.rail.captions.setChecked(self.captions)
        self.rail.captions.clicked.connect(lambda checked: self.set_captions(checked))
        self.rail.audio.clicked.connect(lambda: AudioPopover(self, self.window()).show_at(self.rail.audio, "bottom-left"))
        self.rail.enhance.clicked.connect(lambda: EnhancePopover(self, self.window()).show_at(self.rail.enhance, "bottom-left"))
        self.rail.visualizer.clicked.connect(lambda checked: self.set_visualizer(checked))

        self.visualizer = AudioVisualizer(self)
        self.visualizer.levels.connect(self._levels)
        self.visualizer.status.connect(lambda text: log.info("visualizer: %s", text))
        if s.get("playback.visualizer") and availability()[0]:
            self.rail.visualizer.setChecked(True)

        self._hide_timer = QTimer(self, singleShot=True)
        self._hide_timer.timeout.connect(self._auto_hide)
        self._save_timer = QTimer(self, singleShot=True, interval=800)
        self._save_timer.timeout.connect(self._persist_audio)
        s.changed.connect(self._setting_changed)
        theme().changed.connect(self._apply_theme)

    # ------------------------------------------------------------------ engine
    def ensure_engine(self):
        if self.engine is None:
            from novatube.ui.player.engine import EngineView

            self.engine = EngineView(theme().palette.surface)
            self.surface.addWidget(self.engine)
            b = self.engine.bridge
            b.state.connect(self._on_state)
            b.progress.connect(self._on_progress)
            b.error.connect(self._on_error)
            b.api_failed.connect(self._on_api_failed)
            b.rates.connect(self._on_rates)
            b.rate.connect(self._on_rate)
            self.engine.crashed_callback = self._recover
            self._install_filters()
            self._apply_theme()
        return self.engine

    def _install_filters(self) -> None:
        """Mouse handling on the video (wheel, double-click, movement) without blocking YouTube's own clicks."""
        if self.engine is None:
            return
        for widget in [self.engine, self.engine.focusProxy(), *self.engine.findChildren(QWidget)]:
            if widget is not None and id(widget) not in self._filtered:
                widget.installEventFilter(self)
                widget.setMouseTracking(True)
                self._filtered.add(id(widget))

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:  # noqa: N802
        et = event.type()
        if et == QEvent.Type.ChildAdded:
            QTimer.singleShot(0, self._install_filters)
        elif et == QEvent.Type.MouseMove:
            self.reveal_controls()
        elif et == QEvent.Type.MouseButtonDblClick and self.ctx.settings.get("playback.double_click") == "fullscreen":
            self.fullscreen_requested.emit()
        elif et == QEvent.Type.Wheel:
            action = self.ctx.settings.get("playback.wheel", "volume")
            up = event.angleDelta().y() > 0
            if action == "volume":
                self.change_volume(5 if up else -5)
                self.ctx.toast(f"Volume {self.volume}%") if self.mode == "fullscreen" else None
                return True
            if action == "seek":
                self.seek_relative(5 if up else -5)
                return True
        return False

    def _recover(self) -> None:
        if self.video is not None:
            self.load(self.video, self.position, autoplay=self.state == PLAYING)

    # ------------------------------------------------------------------ public API
    def options(self) -> dict:
        s = self.ctx.settings
        return {
            "nativeControls": bool(s.get("playback.native_controls")),
            "cc": self.captions,
            "ccLang": s.get("playback.caption_lang") or self.ctx.youtube.hl,
            "hl": self.ctx.youtube.hl,
            "privacy": bool(s.get("playback.privacy_mode")),
        }

    def load(self, video: Video, start: float = 0.0, autoplay: bool = True) -> None:
        self.video = video
        self.position = float(start or 0.0)
        self.duration = float(video.duration or 0)
        self.buffered = 0.0
        self.state = UNSTARTED
        self.dock.time.live = video.is_live
        self.dock.set_hd(video.definition == "hd")
        self._update_dock()
        self._load_ambient(video)
        if video.detailed and not video.embeddable:
            self.show_error(101)
            return
        engine = self.ensure_engine()
        if self._api_failed:  # YouTube's script failed earlier (e.g. offline): reload the page and retry
            self._api_failed = False
            engine._load_page()
        self.surface.setCurrentWidget(engine)
        engine.call("load", {"id": video.id, "start": self.position, "autoplay": autoplay, "opts": self.options(),
                             "volume": self.volume, "muted": self.muted, "rate": self.rate})

    def update_video(self, video: Video) -> None:
        """Details arrived for the current video (duration, HD flag, embeddable)."""
        if self.video is None or video.id != self.video.id:
            return
        self.video = video
        if video.duration and not self.duration:
            self.duration = float(video.duration)
        self.dock.set_hd(video.definition == "hd")
        self.dock.time.live = video.is_live
        if not video.embeddable:
            self.show_error(101)
        self._update_dock()

    def clear(self) -> None:
        self.video = None
        if self.engine is not None:
            self.engine.call("clear")
        self.state = UNSTARTED
        self.message.configure("NovaTube Player", "Pick a video to start watching.")
        self.surface.setCurrentWidget(self.message)
        self._update_dock()

    def play(self) -> None:
        if self.engine is not None and self.video is not None:
            if self.state == ENDED:
                self.seek(0)
            self.engine.call("play")

    def pause(self) -> None:
        if self.engine is not None:
            self.engine.call("pause")

    def toggle_play(self) -> None:
        if self.state in (PLAYING, BUFFERING):
            self.pause()
        else:
            self.play()

    @property
    def is_playing(self) -> bool:
        return self.state in (PLAYING, BUFFERING)

    def seek(self, seconds: float) -> None:
        if self.engine is None or self.video is None:
            return
        if self.duration:
            seconds = max(0.0, min(seconds, self.duration - 0.5))
        self.position = max(0.0, seconds)
        self.engine.call("seek", self.position, True)
        self._update_dock()

    def seek_relative(self, delta: float) -> None:
        self.seek(self.position + delta)

    def seek_fraction(self, digit: int) -> None:
        if self.duration:
            self.seek(self.duration * digit / 10)

    def set_volume(self, volume: int) -> None:
        self.volume = max(0, min(100, int(volume)))
        if self.engine is not None:
            self.engine.call("volume", self.volume)
            if self.muted and self.volume > 0:
                self.set_muted(False)
        self.dock.volume.set_state(self.volume, self.muted)
        self._save_timer.start()

    def change_volume(self, delta: int) -> None:
        self.set_volume(self.volume + delta)

    def set_muted(self, muted: bool) -> None:
        self.muted = muted
        if self.engine is not None:
            self.engine.call("mute" if muted else "unmute")
        self.dock.volume.set_state(self.volume, muted)
        self._save_timer.start()

    def toggle_mute(self) -> None:
        self.set_muted(not self.muted)

    def set_rate(self, rate: float) -> None:
        self.rate = float(rate)
        if self.engine is not None:
            self.engine.call("rate", self.rate)
        self.ctx.settings.set("playback.speed", self.rate)

    def speed_step(self, direction: int) -> None:
        rates = sorted(self.rates)
        current = min(range(len(rates)), key=lambda i: abs(rates[i] - self.rate))
        target = rates[max(0, min(len(rates) - 1, current + direction))]
        self.set_rate(target)
        self.ctx.toast(f"Speed {target:g}×")

    def set_captions(self, on: bool) -> None:
        self.captions = bool(on)
        self.rail.captions.setChecked(self.captions)
        self.ctx.settings.set("playback.captions", self.captions)
        if self.video is not None and not self.video.caption and self.video.detailed and on:
            self.ctx.toast("Captions on — this video may only have auto-generated captions, or none.")
        else:
            self.ctx.toast("Captions on" if on else "Captions off")
        self.apply_options()

    def toggle_captions(self) -> None:
        self.set_captions(not self.captions)

    def set_caption_language(self, code: str) -> None:
        self.ctx.settings.set("playback.caption_lang", code or "")
        if self.captions:
            self.apply_options()

    def apply_options(self) -> None:
        """Re-create the embedded player with new parameters, continuing at the same position."""
        if self.engine is None or self.video is None:
            return
        self.engine.call("recreate", self.options(), self.position, self.is_playing, self.volume, self.muted, self.rate)

    def set_chapters(self, chapters: list[Chapter]) -> None:
        self.chapters = chapters
        self.dock.progress.set_chapters(chapters)

    def set_navigation(self, has_previous: bool, has_next: bool) -> None:
        self.dock.transport.set_navigation(has_previous, has_next)

    def show_error(self, code: int) -> None:
        text = ERRORS.get(code, f"The player reported error {code}.")
        video = self.video
        open_btn = ("Open on YouTube", lambda: video and self.ctx.open_external(video.url))
        self.message.configure("Can't play this video here", text, "alert", open_btn, ("Play next", self.next_requested.emit))
        self.surface.setCurrentWidget(self.message)
        self.failed.emit(code, text)

    # ------------------------------------------------------------------ visualiser
    def set_visualizer(self, on: bool) -> None:
        ok, reason = availability()
        if on and not ok:
            self.rail.visualizer.setChecked(False)
            self.ctx.toast(reason)
            return
        self.rail.visualizer.setChecked(on)
        self.ctx.settings.set("playback.visualizer", on)
        self.dock.viz_left.set_active(on)
        self.dock.viz_right.set_active(on)
        if on and self.is_playing:
            self._start_visualizer()
        elif not on:
            self.visualizer.stop()

    def _start_visualizer(self) -> None:
        s = self.ctx.settings
        self.visualizer.start(s.get("playback.visualizer_device", ""), float(s.get("playback.visualizer_gain", 1.0)))

    def set_visualizer_gain(self, gain: float) -> None:
        self.ctx.settings.set("playback.visualizer_gain", gain)
        self.visualizer.gain = gain

    def set_visualizer_device(self, device: str) -> None:
        self.ctx.settings.set("playback.visualizer_device", device or "")
        if self.visualizer.running:
            self.visualizer.stop()
            QTimer.singleShot(300, self._start_visualizer)

    def _levels(self, levels: list) -> None:
        half = len(levels)
        self.dock.viz_left.set_levels(levels[:half])
        self.dock.viz_right.set_levels(levels[:half])

    # ------------------------------------------------------------------ modes
    def set_mode(self, mode: str) -> None:
        self.mode = mode
        self.dock.set_mode(mode)
        mini = mode == "mini"
        full = mode == "fullscreen"
        self.rail.setVisible(not mini)
        if full:
            self.outer.setContentsMargins(0, 0, 0, 0)
            self.body.setContentsMargins(8, 8, 8, 4)
        elif mini:
            self.outer.setContentsMargins(0, 0, 0, 0)
            self.body.setContentsMargins(6, 6, 6, 2)
        else:
            self.outer.setContentsMargins(18, 18, 18, 18)
            self.body.setContentsMargins(10, 10, 10, 4)
        self.reveal_controls()
        self._apply_theme()
        self.updateGeometry()
        self.update()

    def reveal_controls(self) -> None:
        if self._controls_hidden:
            self._controls_hidden = False
            self.dock.show()
            if self.mode != "mini":
                self.rail.show()
        if self._cursor_hidden:
            self._cursor_hidden = False
            QApplication.restoreOverrideCursor()
        if self.mode == "fullscreen":
            seconds = float(self.ctx.settings.get("playback.controls_autohide", 2.5) or 2.5)
            self._hide_timer.start(int(seconds * 1000))

    def _auto_hide(self) -> None:
        if self.mode != "fullscreen" or not self.is_playing:
            return
        if self.dock.underMouse() or self.rail.underMouse():
            self._hide_timer.start(1500)
            return
        self._controls_hidden = True
        self.dock.hide()
        self.rail.hide()
        if not self._cursor_hidden:
            self._cursor_hidden = True
            QApplication.setOverrideCursor(QCursor(Qt.CursorShape.BlankCursor))

    def mouseMoveEvent(self, event) -> None:
        self.reveal_controls()
        super().mouseMoveEvent(event)

    # ------------------------------------------------------------------ geometry
    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return self.mode in ("normal", "theater")

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        m = self.outer.contentsMargins()
        b = self.body.contentsMargins()
        rail = (self.rail.width() + 10) if self.rail.isVisibleTo(self) or self.mode in ("normal", "theater") else 0
        video_w = width - m.left() - m.right() - b.left() - b.right() - rail
        return int(video_w * 9 / 16) + self.dock.height() + 6 + m.top() + m.bottom() + b.top() + b.bottom()

    def width_for_height(self, height: int) -> int:
        m = self.outer.contentsMargins()
        b = self.body.contentsMargins()
        rail = self.rail.width() + 10
        video_h = height - self.dock.height() - 6 - m.top() - m.bottom() - b.top() - b.bottom()
        return int(video_h * 16 / 9) + m.left() + m.right() + b.left() + b.right() + rail

    def sizeHint(self) -> QSize:
        return QSize(960, self.heightForWidth(960))

    # ------------------------------------------------------------------ bridge events
    def _on_state(self, state: int) -> None:
        self.state = state
        playing = state in (PLAYING, BUFFERING)
        self.dock.transport.set_playing(playing)
        if state == PLAYING and self.engine is not None and self.surface.currentWidget() is not self.engine:
            self.surface.setCurrentWidget(self.engine)
        if playing and self.rail.visualizer.isChecked():
            self._start_visualizer()
            self.dock.viz_left.set_active(True)
            self.dock.viz_right.set_active(True)
        elif not playing and self.visualizer.running:
            self.visualizer.stop()
            self.dock.viz_left.set_active(False)
            self.dock.viz_right.set_active(False)
        if self.mode == "fullscreen":
            self.reveal_controls()
        self.state_changed.emit(state)
        if state == ENDED:
            self.ended.emit()

    def _on_progress(self, current: float, duration: float, loaded: float) -> None:
        self.position = current
        if duration > 0:
            self.duration = duration
        self.buffered = loaded
        self._update_dock()
        self.position_changed.emit(self.position, self.duration)

    def _on_error(self, code: int) -> None:
        log.info("Player error %s for %s", code, self.video.id if self.video else "-")
        self.show_error(code)

    def _on_api_failed(self, _reason: str) -> None:
        self._api_failed = True

        def retry() -> None:
            if self.video is not None:
                self.load(self.video, self.position)

        self.message.configure("Couldn't load YouTube's player", "Check your internet connection and try again.",
                               "wifi-off", ("Try again", retry))
        self.surface.setCurrentWidget(self.message)

    def _on_rates(self, rates: list) -> None:
        self.rates = sorted(set(rates)) or list(DEFAULT_RATES)

    def _on_rate(self, rate: float) -> None:
        self.rate = rate

    def _update_dock(self) -> None:
        self.dock.progress.set_state(self.position, self.duration, self.buffered)
        self.dock.time.set_time(self.position, self.duration)

    def _persist_audio(self) -> None:
        self.ctx.settings.set("playback.volume", self.volume)
        self.ctx.settings.set("playback.muted", self.muted)

    def _setting_changed(self, key: str, _value) -> None:
        if key == "playback.ambient":
            self.update()

    # ------------------------------------------------------------------ painting
    def _apply_theme(self) -> None:
        if self.engine is not None:
            bg = theme().palette.surface if self.mode not in ("fullscreen",) else "#000000"
            self.engine.page().setBackgroundColor(QColor(bg))
            self.engine.call("theme", bg, 0 if self.mode == "fullscreen" else 14)
        self.update()

    def _load_ambient(self, video: Video) -> None:
        self._ambient = None

        def loaded(pixmap: QPixmap) -> None:
            image = pixmap.toImage().scaled(2, 1, Qt.AspectRatioMode.IgnoreAspectRatio,
                                            Qt.TransformationMode.SmoothTransformation)
            self._ambient = (QColor(image.pixel(0, 0)), QColor(image.pixel(1, 0)))
            self.update()

        self.ctx.images.load(video.thumbnail(320), loaded, owner=self, max_side=320)

    def paintEvent(self, _event) -> None:
        if self.mode == "fullscreen":
            p = QPainter(self)
            p.fillRect(self.rect(), QColor("#000000"))
            return
        t = theme()
        pal = t.palette
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        m = self.outer.contentsMargins()
        frame = QRectF(self.rect()).adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        radius = 12.0 if self.mode == "mini" else 20.0
        ambient = self.ctx.settings.get("playback.ambient", "subtle")
        if self.mode != "mini" and ambient != "off" and self._ambient is not None:
            strength = 0.55 if ambient == "strong" else 0.28
            left, right = self._ambient
            for i in range(12, 0, -1):
                spread = i * 1.5
                alpha = strength * (1 - i / 13) ** 2
                grad = QLinearGradient(frame.topLeft(), frame.topRight())
                lc, rc = QColor(left), QColor(right)
                lc.setAlphaF(min(1.0, alpha * 1.6))
                rc.setAlphaF(min(1.0, alpha * 1.6))
                grad.setColorAt(0, lc)
                grad.setColorAt(1, rc)
                p.setPen(QPen(grad, 3.0))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawRoundedRect(frame.adjusted(-spread, -spread, spread, spread), radius + spread, radius + spread)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(pal.surface))
        p.drawRoundedRect(frame, radius, radius)
        border = QLinearGradient(frame.bottomLeft(), frame.topRight())
        border.setColorAt(0.0, t.accent(0.95))
        border.setColorAt(0.45, t.accent(0.35))
        border.setColorAt(1.0, t.accent(0.6))
        p.setPen(QPen(border, 1.4))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(frame.adjusted(0.7, 0.7, -0.7, -0.7), radius, radius)
