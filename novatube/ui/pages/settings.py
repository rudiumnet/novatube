"""Settings: appearance, playback, interface, search, notifications, account, storage, shortcuts, about."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Callable

from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QFont, QKeySequence
from PySide6.QtWidgets import (
    QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QKeySequenceEdit, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QProgressBar, QScrollArea, QSlider, QStackedWidget, QVBoxLayout, QWidget,
)

from novatube.app import config
from novatube.app.settings import DEFAULT_SHORTCUTS
from novatube.app.shortcuts import LABELS
from novatube.services.playback import visualizer as viz
from novatube.services.youtube.errors import friendly_message
from novatube.ui.components.common import (
    Button, IconButton, SegmentedControl, ToggleSwitch, label, repolish, section_label,
)
from novatube.ui.pages.base import BasePage
from novatube.ui.pages.playlists import confirm
from novatube.ui.player.popovers import CAPTION_LANGUAGES
from novatube.ui.themes import fonts, icons
from novatube.ui.themes.theme_manager import theme

SECTIONS = [
    ("appearance", "Appearance", "palette"),
    ("playback", "Playback", "play"),
    ("interface", "Interface", "layout"),
    ("search", "Search", "search"),
    ("notifications", "Notifications", "bell"),
    ("account", "Account & API", "key"),
    ("storage", "Storage", "database"),
    ("shortcuts", "Keyboard shortcuts", "keyboard"),
    ("about", "About NovaTube", "info"),
]

REGIONS = [("", "Automatic (system)"), ("US", "United States"), ("GB", "United Kingdom"), ("RO", "Romania"),
           ("DE", "Germany"), ("FR", "France"), ("ES", "Spain"), ("IT", "Italy"), ("NL", "Netherlands"),
           ("PL", "Poland"), ("SE", "Sweden"), ("CA", "Canada"), ("AU", "Australia"), ("IN", "India"),
           ("JP", "Japan"), ("KR", "South Korea"), ("BR", "Brazil"), ("MX", "Mexico"), ("TR", "Türkiye"),
           ("UA", "Ukraine"), ("MD", "Moldova")]
LANGUAGES = [("", "Automatic (system)"), ("en", "English"), ("ro", "Română"), ("de", "Deutsch"), ("fr", "Français"),
             ("es", "Español"), ("it", "Italiano"), ("pt", "Português"), ("pl", "Polski"), ("nl", "Nederlands"),
             ("tr", "Türkçe"), ("uk", "Українська"), ("ru", "Русский"), ("ja", "日本語"), ("ko", "한국어")]


def _fmt_bytes(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


class SettingsSection(QWidget):
    def __init__(self, title: str, subtitle: str = "", parent: QWidget | None = None):
        super().__init__(parent)
        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(0, 0, 0, 24)
        self.root.setSpacing(0)
        heading = QLabel(title)
        heading.setFont(fonts.display_font(30))
        self.root.addWidget(heading)
        if subtitle:
            sub = label(subtitle, "secondary", wrap=True)
            sub.setContentsMargins(0, 4, 0, 8)
            self.root.addWidget(sub)
        self.root.addSpacing(8)

    def group(self, title: str) -> None:
        lbl = section_label(title)
        lbl.setContentsMargins(0, 18, 0, 4)
        self.root.addWidget(lbl)

    def row(self, title: str, description: str, control: QWidget | None = None, stretch_control: bool = False) -> QFrame:
        frame = QFrame()
        frame.setObjectName("SettingsRow")
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(0, 12, 0, 12)
        layout.setSpacing(18)
        text = QVBoxLayout()
        text.setSpacing(2)
        t = QLabel(title)
        t.setFont(fonts.ui_font(16, QFont.Weight.DemiBold))
        text.addWidget(t)
        if description:
            d = label(description, "secondary", wrap=True)
            d.setTextFormat(Qt.TextFormat.RichText)
            d.setOpenExternalLinks(True)
            text.addWidget(d)
        layout.addLayout(text, 3 if stretch_control else 5)
        if control is not None:
            layout.addWidget(control, 2 if stretch_control else 0, Qt.AlignmentFlag.AlignVCenter)
        self.root.addWidget(frame)
        return frame

    def widget(self, widget: QWidget) -> None:
        self.root.addWidget(widget)

    def finish(self) -> None:
        self.root.addStretch(1)


class SettingsPage(BasePage):
    title = "Settings"
    route = "settings"

    def __init__(self, ctx, parent: QWidget | None = None):
        super().__init__(ctx, parent)
        s = ctx.settings
        self.s = s
        root = QHBoxLayout(self)
        root.setContentsMargins(28, 22, 0, 0)
        root.setSpacing(24)
        nav_box = QVBoxLayout()
        title = QLabel("Settings")
        title.setFont(fonts.display_font(32))
        nav_box.addWidget(title)
        nav_box.addSpacing(10)
        self.nav = QListWidget()
        self.nav.setFixedWidth(250)
        self.nav.setIconSize(QSize(20, 20))
        self.nav.setFont(fonts.ui_font(15, QFont.Weight.DemiBold))
        for key, text, icon in SECTIONS:
            item = QListWidgetItem(theme().icon(icon, "text_secondary", 20), text)
            item.setData(Qt.ItemDataRole.UserRole, key)
            item.setSizeHint(QSize(240, 44))
            self.nav.addItem(item)
        nav_box.addWidget(self.nav, 1)
        root.addLayout(nav_box)
        self.stack = QStackedWidget()
        self.sections: dict[str, QWidget] = {}
        for key, text, _icon in SECTIONS:
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            holder = QWidget()
            holder.setObjectName("PageBody")
            outer = QVBoxLayout(holder)
            outer.setContentsMargins(4, 0, 36, 0)
            section = getattr(self, f"_build_{key}")()
            section.setMaximumWidth(900)
            outer.addWidget(section)
            scroll.setWidget(holder)
            self.stack.addWidget(scroll)
            self.sections[key] = scroll
        root.addWidget(self.stack, 1)
        self.nav.currentRowChanged.connect(self._show_row)
        self.nav.setCurrentRow(0)
        theme().changed.connect(self._refresh_nav_icons)

    def _refresh_nav_icons(self) -> None:
        for i, (_k, _t, icon) in enumerate(SECTIONS):
            self.nav.item(i).setIcon(theme().icon(icon, "text_secondary", 20))

    def on_enter(self, params) -> None:
        super().on_enter(params)
        key = params.get("section")
        if key:
            for i, (k, _t, _i) in enumerate(SECTIONS):
                if k == key:
                    self.nav.setCurrentRow(i)
        self._refresh_dynamic()

    def _show_row(self, row: int) -> None:
        self.stack.setCurrentIndex(row)
        self._refresh_dynamic()

    # ------------------------------------------------------------------ control factories
    def _toggle(self, key: str, on_change: Callable[[bool], None] | None = None) -> ToggleSwitch:
        switch = ToggleSwitch(bool(self.s.get(key)))
        switch.toggled.connect(lambda v: (self.s.set(key, v), on_change and on_change(v)))
        self.s.changed.connect(lambda k, v: k == key and switch.isChecked() != bool(v) and switch.setChecked(bool(v)))
        return switch

    def _segmented(self, key: str, options: list[tuple[Any, str]]) -> SegmentedControl:
        control = SegmentedControl(options, self.s.get(key))
        control.changed.connect(lambda v: self.s.set(key, v))
        self.s.changed.connect(lambda k, v: k == key and control.set_value(v))
        return control

    def _combo(self, key: str, options: list[tuple[Any, str]], width: int = 240) -> QComboBox:
        combo = QComboBox()
        combo.setFixedWidth(width)
        for value, text in options:
            combo.addItem(text, value)
        index = combo.findData(self.s.get(key))
        combo.setCurrentIndex(max(0, index))
        combo.currentIndexChanged.connect(lambda i: self.s.set(key, combo.itemData(i)))
        return combo

    def _slider(self, key: str, lo: int, hi: int, scale: float, suffix: str) -> QWidget:
        holder = QWidget()
        layout = QHBoxLayout(holder)
        layout.setContentsMargins(0, 0, 0, 0)
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(lo, hi)
        slider.setFixedWidth(180)
        slider.setValue(int(round(float(self.s.get(key)) / scale)))
        value = label("", "secondary")
        value.setFixedWidth(60)

        def changed(v: int) -> None:
            value.setText(f"{v * scale:g}{suffix}")
            self.s.set(key, v * scale)

        slider.valueChanged.connect(changed)
        value.setText(f"{slider.value() * scale:g}{suffix}")
        layout.addWidget(slider)
        layout.addWidget(value)
        return holder

    # ------------------------------------------------------------------ sections
    def _build_appearance(self) -> QWidget:
        sec = SettingsSection("Appearance", "Make NovaTube look the way you like. Changes apply instantly.")
        sec.row("Theme", "Dark charcoal with red accents, a clean light theme, or follow Windows.",
                self._segmented("appearance.theme", [("dark", "Dark"), ("light", "Light"), ("system", "System")]))
        sec.row("Accent intensity", "How strongly red highlights, glows and active states are drawn.",
                self._segmented("appearance.accent_intensity", [("subtle", "Subtle"), ("balanced", "Balanced"), ("vivid", "Vivid")]))
        sec.row("Ambient glow around the player", "Tints the space around the video with the thumbnail's colours.",
                self._segmented("playback.ambient", [("off", "Off"), ("subtle", "Subtle"), ("strong", "Strong")]))
        sec.row("Dim the interface while playing", "Fades the title bar and sidebar during playback (cinema lighting).",
                self._toggle("playback.dim_ui"))
        sec.finish()
        return sec

    def _build_playback(self) -> QWidget:
        sec = SettingsSection("Playback", "Video plays in YouTube's official embedded player; NovaTube's controls drive it "
                                          "through the IFrame Player API.")
        sec.group("Behaviour")
        sec.row("Autoplay next video", "When a video ends, play the next one from your queue or Watch Next after a short countdown.",
                self._toggle("playback.autoplay_next"))
        sec.row("Resume where you left off", "Continue partially watched videos from their last position.",
                self._toggle("playback.resume"))
        sec.row("Default speed", "Used for every video; changing speed in the player updates this too.",
                self._combo("playback.speed", [(r, f"{r:g}×") for r in (0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0)], 140))
        sec.row("Default layout", "Theater mode spans the player across the full width.",
                self._segmented("playback.layout", [("default", "Default"), ("theater", "Theater")]))
        sec.row("When leaving the watch page", "Keep watching in a floating mini player, or pause.",
                self._segmented("playback.on_leave", [("mini", "Mini player"), ("pause", "Pause")]))
        sec.row("Pause when NovaTube is minimised", "Doesn't apply while the mini player is open.",
                self._toggle("playback.pause_on_minimize"))
        sec.row("Loop videos", "Restart the current video when it ends.", self._toggle("playback.loop"))
        sec.group("Captions")
        sec.row("Show captions by default", "Uses YouTube's captions when a video has them (cc_load_policy).",
                self._toggle("playback.captions"))
        sec.row("Preferred caption language", "Falls back to what the video offers.",
                self._combo("playback.caption_lang", CAPTION_LANGUAGES, 220))
        sec.group("Quality")
        sec.row("Video quality", "<b>Automatic.</b> YouTube's embedded player chooses the resolution from the player size "
                "and your connection; the IFrame API no longer allows apps to pick it. Theater and fullscreen usually "
                "get higher resolutions. Enable YouTube's built-in controls to use YouTube's own quality menu.", None)
        sec.row("Show YouTube's built-in controls", "Adds YouTube's control bar inside the video in addition to NovaTube's dock.",
                self._toggle("playback.native_controls"))
        sec.row("Privacy-enhanced mode", "Load the player from youtube-nocookie.com.", self._toggle("playback.privacy_mode"))
        sec.group("Mouse")
        sec.row("Double-click on the video", "", self._segmented("playback.double_click", [("fullscreen", "Fullscreen"), ("none", "Nothing")]))
        sec.row("Mouse wheel over the video", "Single clicks always go to YouTube's player (play/pause, ads, links).",
                self._segmented("playback.wheel", [("volume", "Volume"), ("seek", "Seek ±5 s"), ("none", "Nothing")]))
        sec.row("Hide controls in fullscreen after", "", self._slider("playback.controls_autohide", 1, 8, 1, " s"))
        sec.group("Visualiser")
        ok, reason = viz.availability()
        switch = self._toggle("playback.visualizer")
        switch.setEnabled(ok)
        sec.row("Audio visualiser", reason or "Spectrum bars around the play button, analysed from your PC's audio output "
                "(WASAPI loopback). Audio never leaves your computer.", switch)
        sec.finish()
        return sec

    def _build_interface(self) -> QWidget:
        sec = SettingsSection("Interface")
        sec.row("Sidebar", "Remember your last choice, or always start expanded / collapsed.",
                self._segmented("interface.sidebar_mode", [("remember", "Remember"), ("expanded", "Expanded"), ("collapsed", "Collapsed")]))
        sec.row("Collapse the sidebar on the watch page", "Gives the player more room.", self._toggle("interface.collapse_on_watch"))
        sec.row("Video card density", "How many videos fit in a row.",
                self._segmented("interface.card_density", [("compact", "Compact"), ("comfortable", "Comfortable"), ("spacious", "Spacious")]))
        sec.row("Featured carousel on Home", "", self._toggle("interface.show_featured"))
        sec.row("Continue Watching on Home", "", self._toggle("interface.show_continue"))
        sec.row("Content region", "Trending charts and search results are tailored to this country.",
                self._combo("interface.region", REGIONS))
        sec.row("Content language", "Category names, captions and search relevance.", self._combo("interface.language", LANGUAGES))
        sec.finish()
        return sec

    def _build_search(self) -> QWidget:
        sec = SettingsSection("Search", "Search uses YouTube Data API search.list (100 quota units per results page). "
                                        "Results are cached for an hour and identical requests are merged.")
        sec.row("Online suggestions", "Suggest queries while you type using Google's public suggestion service "
                "(sends what you type to Google). Your own search history is always suggested.",
                self._toggle("search.suggestions_online"))
        sec.row("Save search history", "Stored only on this PC.", self._toggle("search.save_history"))
        sec.row("SafeSearch", "Filter restricted content from search results.",
                self._segmented("search.safe_search", [("none", "Off"), ("moderate", "Moderate"), ("strict", "Strict")]))
        sec.row("Load ‘Related’ automatically", "The watch page's Related tab runs a search for the video's topic "
                "(100 units, cached for a day). Turn off to load it only when you ask.", self._toggle("search.related_via_search"))
        clear = Button("Clear search history", "danger", "trash", size="sm")
        clear.clicked.connect(lambda: confirm(self.window(), "Clear search history", "Delete all saved searches?")
                              and (self.ctx.library.clear_search_history(), self.ctx.toast("Search history cleared")))
        sec.row("Search history", "", clear)
        sec.finish()
        return sec

    def _build_notifications(self) -> QWidget:
        sec = SettingsSection("Notifications", "YouTube's API has no notifications feed, so NovaTube checks your subscribed "
                                               "and followed channels' public upload feeds (no API quota).")
        sec.row("New uploads", "Notify me when channels I follow or subscribe to upload.", self._toggle("notifications.new_uploads"))
        sec.row("Check every", "", self._combo("notifications.interval_min",
                                               [(15, "15 minutes"), (30, "30 minutes"), (60, "1 hour"), (120, "2 hours")], 160))
        sec.row("Desktop notifications", "Also show Windows notifications from the system tray.", self._toggle("notifications.desktop"))
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 0, 0, 0)
        check = Button("Check now", "outline", "refresh", size="sm")
        check.clicked.connect(lambda: (self.ctx.notifications.check_uploads(), self.ctx.toast("Checking for new uploads…")))
        clear = Button("Clear all", "ghost", "trash", size="sm")
        clear.clicked.connect(lambda: (self.ctx.notifications.clear(), self.ctx.toast("Notifications cleared")))
        h.addWidget(check)
        h.addWidget(clear)
        sec.row("Notification list", "", row)
        sec.finish()
        return sec

    def _build_account(self) -> QWidget:
        sec = SettingsSection("Account & API", "NovaTube talks to YouTube with your own Google Cloud credentials. "
                                               "Nothing is sent anywhere else.")
        sec.group("YouTube Data API key")
        key_box = QWidget()
        kb = QHBoxLayout(key_box)
        kb.setContentsMargins(0, 0, 0, 0)
        self.key_edit = QLineEdit(self.ctx.account.api_key())
        self.key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.key_edit.setPlaceholderText("AIza…")
        self.key_edit.setMinimumWidth(300)
        show = IconButton("eye", "Show / hide", 36, 18)
        show.clicked.connect(lambda: self.key_edit.setEchoMode(
            QLineEdit.EchoMode.Normal if self.key_edit.echoMode() == QLineEdit.EchoMode.Password else QLineEdit.EchoMode.Password))
        save = Button("Save && test", "primary", size="sm")
        save.clicked.connect(self._save_key)
        kb.addWidget(self.key_edit, 1)
        kb.addWidget(show)
        kb.addWidget(save)
        sec.row("API key", f'Create one in <a href="{config.CLOUD_CREDENTIALS_URL}">Google Cloud Console → Credentials</a> '
                f'after enabling <a href="{config.CLOUD_CONSOLE_URL}">YouTube Data API v3</a>. Stored in Windows Credential Manager.',
                key_box, stretch_control=True)
        self.key_status = label("", "muted", wrap=True)
        sec.widget(self.key_status)
        quota_box = QWidget()
        qb = QVBoxLayout(quota_box)
        qb.setContentsMargins(0, 0, 0, 0)
        self.quota_bar = QProgressBar()
        self.quota_bar.setRange(0, config.DEFAULT_DAILY_QUOTA)
        self.quota_bar.setTextVisible(False)
        self.quota_bar.setFixedWidth(260)
        self.quota_text = label("", "secondary")
        qb.addWidget(self.quota_bar)
        qb.addWidget(self.quota_text)
        sec.row("Quota used today (estimate)", "Counted by NovaTube from documented unit costs; resets at midnight Pacific Time. "
                "Search = 100 units, most reads = 1, writes = 50.", quota_box)
        self.ctx.youtube.events.quota.connect(self._update_quota)

        sec.group("Google sign-in")
        self.account_status = label("", "")
        self.account_status.setFont(fonts.ui_font(15, QFont.Weight.DemiBold))
        self.sign_btn = Button("", "primary", "login", size="sm")
        self.sign_btn.clicked.connect(self._sign_in_out)
        status_box = QWidget()
        sb = QHBoxLayout(status_box)
        sb.setContentsMargins(0, 0, 0, 0)
        sb.addWidget(self.account_status)
        sb.addWidget(self.sign_btn)
        sec.row("Status", "Sign-in happens in your browser on accounts.google.com; NovaTube never sees your password. "
                "Grants: manage your YouTube account (subscribe, rate, playlists).", status_box)
        client_box = QWidget()
        cb = QGridLayout(client_box)
        cb.setContentsMargins(0, 0, 0, 0)
        self.client_id = QLineEdit(self.ctx.account.client_id)
        self.client_id.setPlaceholderText("Client ID (….apps.googleusercontent.com)")
        self.client_secret = QLineEdit(self.ctx.account.client_secret)
        self.client_secret.setEchoMode(QLineEdit.EchoMode.Password)
        self.client_secret.setPlaceholderText("Client secret")
        save_client = Button("Save", "outline", size="sm")
        save_client.clicked.connect(self._save_client)
        import_btn = Button("Import client_secret.json…", "ghost", "upload", size="sm")
        import_btn.clicked.connect(self._import_client)
        cb.addWidget(self.client_id, 0, 0, 1, 2)
        cb.addWidget(self.client_secret, 1, 0, 1, 2)
        cb.addWidget(save_client, 2, 0)
        cb.addWidget(import_btn, 2, 1)
        sec.row("OAuth client (Desktop app)", f'Create an OAuth client of type <b>Desktop app</b> in '
                f'<a href="{config.CLOUD_CREDENTIALS_URL}">Google Cloud Console</a> and add yourself as a test user on the '
                "OAuth consent screen. While the app is in <i>Testing</i>, Google expires sign-ins after 7 days.",
                client_box, stretch_control=True)
        sec.row("Revoke access", f'You can remove NovaTube\'s access at any time in your '
                f'<a href="{config.GOOGLE_PERMISSIONS_URL}">Google Account → Third-party connections</a>.', None)
        self.ctx.account.state_changed.connect(self._refresh_dynamic)
        sec.finish()
        return sec

    def _build_storage(self) -> QWidget:
        sec = SettingsSection("Storage", "Everything NovaTube saves lives in your user profile, not next to the executable.")
        folder = Button("Open folder", "outline", "folder", size="sm")
        folder.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(config.user_data_dir()))))
        sec.row("Data folder", str(config.user_data_dir()), folder)
        self.image_size = Button("Clear image cache", "ghost", "trash", size="sm")
        self.image_size.clicked.connect(lambda: (self.ctx.images.clear_disk(), self.ctx.toast("Image cache cleared"),
                                                 self._refresh_dynamic()))
        self.image_label = sec.row("Thumbnail cache", "Calculating…", self.image_size)
        api_clear = Button("Clear metadata cache", "ghost", "trash", size="sm")
        api_clear.clicked.connect(lambda: (self.ctx.repos.api_cache.clear(), self.ctx.recommendations.invalidate(),
                                           self.ctx.toast("Metadata cache cleared"), self._refresh_dynamic()))
        self.api_label = sec.row("YouTube metadata cache", "Calculating…", api_clear)
        history = Button("Clear watch history", "danger", "trash", size="sm")
        history.clicked.connect(lambda: confirm(self.window(), "Clear watch history", "Delete all watch history and resume positions?")
                                and (self.ctx.library.clear_history(), self.ctx.toast("Watch history cleared")))
        sec.row("Watch history", "Used for Continue Watching, resume positions and recommendations.", history)
        io_box = QWidget()
        io = QHBoxLayout(io_box)
        io.setContentsMargins(0, 0, 0, 0)
        export = Button("Export…", "outline", "download", size="sm")
        export.clicked.connect(self._export)
        imp = Button("Import…", "outline", "upload", size="sm")
        imp.clicked.connect(self._import)
        io.addWidget(export)
        io.addWidget(imp)
        sec.row("Back up your NovaTube data", "Playlists, Watch Later, history, follows, hidden items and settings as JSON "
                "(no passwords or keys).", io_box)
        reset = Button("Reset settings", "danger", "refresh", size="sm")
        reset.clicked.connect(lambda: confirm(self.window(), "Reset settings", "Restore all settings to their defaults?")
                              and (self.s.reset(), self.ctx.toast("Settings restored to defaults")))
        sec.row("Reset", "Your library and credentials are kept.", reset)
        sec.finish()
        return sec

    def _build_shortcuts(self) -> QWidget:
        sec = SettingsSection("Keyboard shortcuts", "Player shortcuts work on the watch page and in the mini player. "
                                                    "Number keys 0–9 jump to 0–90% of the video.")
        self.shortcut_edits: dict[str, QKeySequenceEdit] = {}
        self.conflict_label = label("", "error", wrap=True)
        sec.widget(self.conflict_label)
        for group, prefix in (("Player", "player."), ("App", "app.")):
            sec.group(group)
            for action in DEFAULT_SHORTCUTS:
                if not action.startswith(prefix):
                    continue
                box = QWidget()
                h = QHBoxLayout(box)
                h.setContentsMargins(0, 0, 0, 0)
                edit = QKeySequenceEdit(QKeySequence(self.s.shortcut(action), QKeySequence.SequenceFormat.PortableText))
                edit.setMaximumSequenceLength(1)
                edit.setFixedWidth(170)
                edit.editingFinished.connect(lambda a=action, e=edit: self._set_shortcut(a, e))
                reset = IconButton("refresh", "Reset to default", 32, 16)
                reset.clicked.connect(lambda _=False, a=action, e=edit: (e.setKeySequence(QKeySequence(DEFAULT_SHORTCUTS[a])),
                                                                          self._set_shortcut(a, e)))
                clear = IconButton("close", "Remove shortcut", 32, 16)
                clear.clicked.connect(lambda _=False, a=action, e=edit: (e.clear(), self._set_shortcut(a, e)))
                h.addWidget(edit)
                h.addWidget(reset)
                h.addWidget(clear)
                sec.row(LABELS.get(action, action), "", box)
                self.shortcut_edits[action] = edit
        reset_all = Button("Reset all shortcuts", "outline", "refresh", size="sm")
        reset_all.clicked.connect(self._reset_shortcuts)
        sec.widget(reset_all)
        sec.finish()
        self._check_conflicts()
        return sec

    def _build_about(self) -> QWidget:
        sec = SettingsSection("About NovaTube")
        head = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(icons.logo_pixmap(96))
        head.addWidget(logo)
        text = QVBoxLayout()
        name = QLabel()
        name.setTextFormat(Qt.TextFormat.RichText)
        name.setText(f'<span style="font-size:34px; font-weight:800; font-style:italic;">Nova'
                     f'<span style="color:{theme().palette.accent};">Tube</span></span>')
        text.addWidget(name)
        text.addWidget(label(f"Version {config.APP_VERSION} · Python {sys.version.split()[0]} · Qt {self._qt_version()}", "secondary"))
        text.addWidget(label("A customizable desktop client for YouTube.", "secondary"))
        head.addLayout(text, 1)
        holder = QWidget()
        holder.setLayout(head)
        sec.widget(holder)
        sec.group("Legal")
        sec.row("Unofficial client", "NovaTube is an independent project. It isn't affiliated with, endorsed by or sponsored by "
                "YouTube or Google. Videos play in YouTube's official embedded player.", None)
        sec.row("Terms", f'By using NovaTube you agree to the <a href="{config.YOUTUBE_TOS_URL}">YouTube Terms of Service</a>. '
                f'NovaTube uses YouTube API Services; see the <a href="{config.GOOGLE_PRIVACY_URL}">Google Privacy Policy</a>.', None)
        sec.row("Your data", "NovaTube stores your library, settings and caches on this PC only. Credentials go to the Windows "
                f'Credential Manager. Revoke access in your <a href="{config.GOOGLE_PERMISSIONS_URL}">Google Account</a>.', None)
        sec.row("Open-source components", "Qt / PySide6 (LGPLv3), Barlow typeface (SIL Open Font License), requests, keyring. "
                "Licence texts ship in the THIRD_PARTY_NOTICES file.", None)
        logs = Button("Open log folder", "ghost", "folder", size="sm")
        logs.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(config.log_dir()))))
        sec.row("Diagnostics", "Logs help when something misbehaves.", logs)
        sec.finish()
        return sec

    @staticmethod
    def _qt_version() -> str:
        from PySide6 import __version__

        return __version__

    # ------------------------------------------------------------------ actions
    def _refresh_dynamic(self) -> None:
        ctx = self.ctx
        self._update_quota(ctx.youtube.quota_used_today())
        if ctx.demo:
            self.account_status.setText("Demo mode — sign-in disabled")
            self.sign_btn.hide()
        elif ctx.account.is_signed_in():
            profile = ctx.account.profile
            self.account_status.setText(f"Signed in as {profile.get('title') or 'your Google account'}")
            self.sign_btn.setText("Sign out")
            self.sign_btn.set_variant("outline")
            self.sign_btn.set_icon_name("logout")
            self.sign_btn.show()
        else:
            self.account_status.setText("Not signed in" + ("" if ctx.account.is_configured() else " · OAuth client not set up"))
            self.sign_btn.setText("Sign in with Google")
            self.sign_btn.set_variant("primary")
            self.sign_btn.set_icon_name("login")
            self.sign_btn.setEnabled(ctx.account.is_configured())
            self.sign_btn.show()
        try:
            self.image_label.findChildren(QLabel)[1].setText(f"{_fmt_bytes(ctx.images.disk_usage())} on disk")
            count, size = ctx.repos.api_cache.stats()
            self.api_label.findChildren(QLabel)[1].setText(f"{count:,} entries · {_fmt_bytes(size)}")
        except (IndexError, OSError):
            pass

    def _update_quota(self, used: int) -> None:
        if not hasattr(self, "quota_bar"):
            return
        self.quota_bar.setValue(min(used, self.quota_bar.maximum()))
        self.quota_text.setText(f"{used:,} of {config.DEFAULT_DAILY_QUOTA:,} units")

    def _save_key(self) -> None:
        key = self.key_edit.text().strip()
        if not key:
            self.ctx.account.set_api_key("")
            self.key_status.setText("API key removed.")
            return
        self.key_status.setText("Testing the key…")

        def ok(_r) -> None:
            self.ctx.account.set_api_key(key)
            self.key_status.setText("✓ Key works and is saved.")
            set_role_label(self.key_status, "success")
            self.ctx.recommendations.invalidate()

        def failed(exc) -> None:
            self.key_status.setText(f"✗ {friendly_message(exc)}")
            set_role_label(self.key_status, "error")

        self.ctx.run(self.ctx.youtube.test_api_key, key, on_done=ok, on_error=failed, owner=self)

    def _save_client(self) -> None:
        self.ctx.account.set_client(self.client_id.text(), self.client_secret.text())
        self.ctx.toast("OAuth client saved")
        self._refresh_dynamic()

    def _import_client(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Import OAuth client", str(Path.home() / "Downloads"), "JSON (*.json)")
        if not path:
            return
        try:
            self.ctx.account.import_client_file(Path(path).read_text("utf-8"))
        except Exception as exc:
            self.ctx.toast(f"Couldn't import: {exc}", "error")
            return
        self.client_id.setText(self.ctx.account.client_id)
        self.client_secret.setText(self.ctx.account.client_secret)
        self.ctx.toast("OAuth client imported")
        self._refresh_dynamic()

    def _sign_in_out(self) -> None:
        if self.ctx.account.is_signed_in():
            self.ctx.account.sign_out()
        else:
            self.ctx.account.sign_in()
            self.ctx.toast("Continue signing in in your browser…")

    def _export(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Export NovaTube data", str(Path.home() / "NovaTube backup.json"), "JSON (*.json)")
        if not path:
            return
        Path(path).write_text(self.ctx.library.dumps(self.ctx.library.export_data()), "utf-8")
        self.ctx.toast("Exported your NovaTube data", "success")

    def _import(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Import NovaTube data", str(Path.home()), "JSON (*.json)")
        if not path:
            return
        try:
            message = self.ctx.library.import_data(json.loads(Path(path).read_text("utf-8")))
        except Exception as exc:
            self.ctx.toast(f"Import failed: {exc}", "error")
            return
        self.ctx.toast(message, "success")

    def _set_shortcut(self, action: str, edit: QKeySequenceEdit) -> None:
        seq = edit.keySequence().toString(QKeySequence.SequenceFormat.PortableText)
        self.s.set_shortcut(action, seq)
        self._check_conflicts()

    def _reset_shortcuts(self) -> None:
        self.s.set("shortcuts", dict(DEFAULT_SHORTCUTS))
        for action, edit in self.shortcut_edits.items():
            edit.setKeySequence(QKeySequence(DEFAULT_SHORTCUTS[action]))
        self._check_conflicts()

    def _check_conflicts(self) -> None:
        shortcuts = self.s.get("shortcuts", {})
        seen: dict[str, list[str]] = {}
        for action, seq in shortcuts.items():
            if seq:
                seen.setdefault(seq.lower(), []).append(LABELS.get(action, action))
        clashes = [f"{seq}: {', '.join(names)}" for seq, names in seen.items() if len(names) > 1]
        self.conflict_label.setText(("Conflicting shortcuts — only the first one works: " + "; ".join(clashes)) if clashes else "")
        self.conflict_label.setVisible(bool(clashes))


def set_role_label(lbl: QLabel, role: str) -> None:
    lbl.setProperty("role", role)
    repolish(lbl)
