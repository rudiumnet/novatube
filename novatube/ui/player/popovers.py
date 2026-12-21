"""Player popovers: playback settings, audio options and enhancements."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QSlider, QWidget

from novatube.services.playback import visualizer as viz
from novatube.ui.components.common import Divider, Popover, SegmentedControl, ToggleSwitch, label, section_label

CAPTION_LANGUAGES = [
    ("", "App language"), ("en", "English"), ("ro", "Română"), ("es", "Español"), ("fr", "Français"),
    ("de", "Deutsch"), ("it", "Italiano"), ("pt", "Português"), ("ru", "Русский"), ("uk", "Українська"),
    ("pl", "Polski"), ("tr", "Türkçe"), ("ja", "日本語"), ("ko", "한국어"), ("zh-Hans", "中文 (简体)"),
    ("ar", "العربية"), ("hi", "हिन्दी"),
]


def _toggle_row(popover: Popover, text: str, checked: bool, tooltip: str = "") -> ToggleSwitch:
    row = QHBoxLayout()
    lbl = label(text)
    if tooltip:
        lbl.setToolTip(tooltip)
    row.addWidget(lbl)
    row.addStretch(1)
    switch = ToggleSwitch(checked)
    row.addWidget(switch)
    popover.body.addLayout(row)
    return switch


class PlayerSettingsPopover(Popover):
    rate_chosen = Signal(float)

    def __init__(self, player, parent: QWidget | None = None):
        super().__init__(parent, width=400)
        self.player = player
        s = player.ctx.settings
        self.body.addWidget(label("Playback", "h3"))
        self.body.addWidget(section_label("Speed"))
        rates = player.rates or [0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0]
        speed = SegmentedControl([(r, f"{r:g}×") for r in rates], player.rate)
        speed.layout().setSpacing(4)
        speed.changed.connect(player.set_rate)
        self.body.addWidget(speed)

        self.body.addWidget(section_label("Quality"))
        quality = "Auto — chosen by YouTube"
        if player.video is not None and player.video.definition == "hd":
            quality += " · source available in HD"
        self.body.addWidget(label(quality))
        self.body.addWidget(label("YouTube's embedded player picks the resolution from the player size and your connection. "
                                  "The IFrame API no longer lets apps choose it; a larger player (theater / fullscreen) "
                                  "usually gets a higher resolution. Turn on YouTube's built-in controls below to use "
                                  "YouTube's own quality menu.", "muted", wrap=True))
        self.body.addWidget(Divider())
        loop = _toggle_row(self, "Loop this video", bool(s.get("playback.loop")))
        loop.toggled.connect(lambda v: s.set("playback.loop", v))
        autoplay = _toggle_row(self, "Autoplay next video", bool(s.get("playback.autoplay_next", True)))
        autoplay.toggled.connect(lambda v: s.set("playback.autoplay_next", v))
        captions = _toggle_row(self, "Captions", player.captions,
                               "Shows YouTube's captions when the video has them (reloads the player at the same position)")
        captions.toggled.connect(lambda v: player.set_captions(v))
        lang_row = QHBoxLayout()
        lang_row.addWidget(label("Caption language", "secondary"))
        lang_row.addStretch(1)
        combo = QComboBox()
        for code, name in CAPTION_LANGUAGES:
            combo.addItem(name, code)
        current = s.get("playback.caption_lang", "")
        combo.setCurrentIndex(max(0, next((i for i, (c, _n) in enumerate(CAPTION_LANGUAGES) if c == current), 0)))
        combo.currentIndexChanged.connect(lambda i: player.set_caption_language(combo.itemData(i)))
        lang_row.addWidget(combo)
        self.body.addLayout(lang_row)
        self.body.addWidget(Divider())
        native = _toggle_row(self, "Show YouTube's built-in controls", bool(s.get("playback.native_controls")),
                             "Adds YouTube's own control bar inside the video (incl. its quality menu). "
                             "NovaTube's dock keeps working alongside it.")
        native.toggled.connect(lambda v: (s.set("playback.native_controls", v), player.apply_options()))
        privacy = _toggle_row(self, "Privacy-enhanced mode (youtube-nocookie.com)", bool(s.get("playback.privacy_mode")))
        privacy.toggled.connect(lambda v: (s.set("playback.privacy_mode", v), player.apply_options()))


class AudioPopover(Popover):
    def __init__(self, player, parent: QWidget | None = None):
        super().__init__(parent, width=380)
        self.player = player
        s = player.ctx.settings
        self.body.addWidget(label("Audio", "h3"))
        row = QHBoxLayout()
        row.addWidget(label("Volume"))
        self.value = label(f"{player.volume}%", "secondary")
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(0, 100)
        slider.setValue(player.volume)
        slider.valueChanged.connect(lambda v: (player.set_volume(v), self.value.setText(f"{v}%")))
        row.addWidget(slider, 1)
        row.addWidget(self.value)
        self.body.addLayout(row)
        mute = _toggle_row(self, "Mute", player.muted)
        mute.toggled.connect(lambda v: player.set_muted(v))
        self.body.addWidget(label("Volume, mute and speed are remembered between videos and sessions.", "muted", wrap=True))
        self.body.addWidget(Divider())
        self.body.addWidget(section_label("Visualiser"))
        ok, reason = viz.availability()
        enabled = _toggle_row(self, "Show audio visualiser", bool(s.get("playback.visualizer")) and ok)
        enabled.setEnabled(ok)
        enabled.toggled.connect(player.set_visualizer)
        if not ok:
            self.body.addWidget(label(reason, "muted", wrap=True))
            return
        gain_row = QHBoxLayout()
        gain_row.addWidget(label("Sensitivity", "secondary"))
        gain = QSlider(Qt.Orientation.Horizontal)
        gain.setRange(25, 400)
        gain.setValue(int(float(s.get("playback.visualizer_gain", 1.0)) * 100))
        gain.valueChanged.connect(lambda v: player.set_visualizer_gain(v / 100))
        gain_row.addWidget(gain, 1)
        self.body.addLayout(gain_row)
        device_row = QHBoxLayout()
        device_row.addWidget(label("Output device", "secondary"))
        combo = QComboBox()
        combo.addItem("Default speakers", "")
        for name in viz.loopback_devices():
            combo.addItem(name, name)
        current = s.get("playback.visualizer_device", "")
        index = combo.findData(current)
        combo.setCurrentIndex(max(0, index))
        combo.currentIndexChanged.connect(lambda i: player.set_visualizer_device(combo.itemData(i)))
        device_row.addWidget(combo, 1)
        self.body.addLayout(device_row)
        self.body.addWidget(label("The visualiser analyses what your PC is playing (WASAPI loopback), so other apps' sound "
                                  "shows up too. Audio never leaves your computer.", "muted", wrap=True))


class EnhancePopover(Popover):
    def __init__(self, player, parent: QWidget | None = None):
        super().__init__(parent, width=380)
        self.player = player
        s = player.ctx.settings
        self.body.addWidget(label("Enhancements", "h3"))
        self.body.addWidget(label("These change NovaTube's presentation around the player. The video picture itself is "
                                  "never altered — YouTube's player isn't modified.", "muted", wrap=True))
        self.body.addWidget(section_label("Ambient glow"))
        ambient = SegmentedControl([("off", "Off"), ("subtle", "Subtle"), ("strong", "Strong")],
                                   s.get("playback.ambient", "subtle"))
        ambient.changed.connect(lambda v: (s.set("playback.ambient", v), player.update()))
        self.body.addWidget(ambient)
        self.body.addWidget(label("Tints the space around the player with colours from the video's thumbnail.", "muted", wrap=True))
        self.body.addWidget(Divider())
        dim = _toggle_row(self, "Dim the interface while playing", bool(s.get("playback.dim_ui")))
        dim.toggled.connect(lambda v: s.set("playback.dim_ui", v))
        resume = _toggle_row(self, "Resume where I left off", bool(s.get("playback.resume", True)))
        resume.toggled.connect(lambda v: s.set("playback.resume", v))
        pause = _toggle_row(self, "Pause when NovaTube is minimised", bool(s.get("playback.pause_on_minimize")))
        pause.toggled.connect(lambda v: s.set("playback.pause_on_minimize", v))
