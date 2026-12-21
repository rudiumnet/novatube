"""First-run setup: connect NovaTube to YouTube with your own API key (or try the demo)."""
from __future__ import annotations

import sys

from PySide6.QtCore import QProcess, Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from novatube.app import config
from novatube.services.youtube.errors import friendly_message
from novatube.ui.components.common import Button, IconButton, label
from novatube.ui.pages.base import ScrollPage
from novatube.ui.themes import fonts, icons
from novatube.ui.themes.theme_manager import theme


class StepCard(QFrame):
    def __init__(self, number: int, title: str, text: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.setProperty("card", True)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(16)
        badge = QLabel(str(number))
        badge.setFixedSize(36, 36)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setFont(fonts.ui_font(17, QFont.Weight.Bold))
        badge.setStyleSheet(f"background: {theme().palette.accent}; color: white; border-radius: 18px;")
        layout.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)
        self.body = QVBoxLayout()
        self.body.setSpacing(6)
        t = QLabel(title)
        t.setFont(fonts.ui_font(18, QFont.Weight.Bold))
        self.body.addWidget(t)
        d = label(text, "secondary", wrap=True)
        d.setTextFormat(Qt.TextFormat.RichText)
        d.setOpenExternalLinks(True)
        self.body.addWidget(d)
        layout.addLayout(self.body, 1)


class SetupPage(ScrollPage):
    title = "Welcome"
    route = "setup"

    def __init__(self, ctx, parent: QWidget | None = None):
        super().__init__(ctx, parent, margins=(60, 40, 60, 40), spacing=18)
        hero = QHBoxLayout()
        hero.setSpacing(22)
        logo = QLabel()
        logo.setPixmap(icons.logo_pixmap(110))
        hero.addWidget(logo)
        text = QVBoxLayout()
        title = QLabel()
        title.setTextFormat(Qt.TextFormat.RichText)
        title.setFont(fonts.display_font(46))
        self._title = title
        self._render_title()
        text.addWidget(title)
        text.addWidget(label("Connect NovaTube to YouTube to start browsing. You'll use your own free YouTube Data API "
                             "key — it takes about two minutes and keeps your usage private.", "secondary", wrap=True))
        hero.addLayout(text, 1)
        self.content.addLayout(hero)
        theme().changed.connect(self._render_title)

        self.content.addWidget(StepCard(1, "Create a Google Cloud project",
                                        f'Open <a href="https://console.cloud.google.com/projectcreate">Google Cloud Console</a>, '
                                        "create a project (any name), then enable "
                                        f'<a href="{config.CLOUD_CONSOLE_URL}">YouTube Data API v3</a> for it.'))
        self.content.addWidget(StepCard(2, "Create an API key",
                                        f'In <a href="{config.CLOUD_CREDENTIALS_URL}">APIs &amp; Services → Credentials</a>, choose '
                                        "<b>Create credentials → API key</b>. Optionally restrict it to the YouTube Data API v3."))
        step3 = StepCard(3, "Paste your key", "NovaTube checks it with a single request (1 quota unit) and stores it in "
                                              "Windows Credential Manager.")
        row = QHBoxLayout()
        self.key = QLineEdit()
        self.key.setPlaceholderText("AIza…")
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.key.returnPressed.connect(self._validate)
        show = IconButton("eye", "Show / hide key", 38, 18)
        show.clicked.connect(lambda: self.key.setEchoMode(
            QLineEdit.EchoMode.Normal if self.key.echoMode() == QLineEdit.EchoMode.Password else QLineEdit.EchoMode.Password))
        self.go = Button("Validate && continue", "primary", "arrow-right")
        self.go.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.go.clicked.connect(self._validate)
        row.addWidget(self.key, 1)
        row.addWidget(show)
        row.addWidget(self.go)
        step3.body.addLayout(row)
        self.status = label("", "muted", wrap=True)
        step3.body.addWidget(self.status)
        self.content.addWidget(step3)
        self.content.addWidget(StepCard(4, "Optional: sign in with Google",
                                        "To subscribe, like videos and use your YouTube playlists, create an OAuth client of type "
                                        "<b>Desktop app</b> and add it in Settings → Account & API. Without it you can still follow "
                                        "channels locally, keep playlists, history and Watch Later in NovaTube."))
        demo_row = QHBoxLayout()
        demo_row.addWidget(label("Just looking around?", "secondary"))
        demo = Button("Explore the offline demo", "outline", "play")
        demo.setToolTip("Restarts NovaTube with sample Blender open movies — no key needed")
        demo.clicked.connect(self._demo)
        demo_row.addWidget(demo)
        demo_row.addStretch(1)
        self.content.addLayout(demo_row)
        self.content.addWidget(label(f'NovaTube is an unofficial client. By using it you agree to the '
                                     f'<a href="{config.YOUTUBE_TOS_URL}">YouTube Terms of Service</a>; see also the '
                                     f'<a href="{config.GOOGLE_PRIVACY_URL}">Google Privacy Policy</a>.', "muted", wrap=True))
        for lbl in self.findChildren(QLabel):
            if "<a " in lbl.text():
                lbl.setTextFormat(Qt.TextFormat.RichText)
                lbl.setOpenExternalLinks(True)
        self.content.addStretch(1)

    def _render_title(self) -> None:
        self._title.setText(f'Welcome to Nova<span style="color:{theme().palette.accent};">Tube</span>')

    def on_enter(self, params) -> None:
        super().on_enter(params)
        self.key.setText(self.ctx.account.api_key())
        self.key.setFocus()

    def _validate(self) -> None:
        key = self.key.text().strip()
        if not key:
            self.status.setText("Paste the API key first.")
            return
        self.go.setEnabled(False)
        self.status.setText("Checking your key with YouTube…")

        def ok(_r) -> None:
            self.go.setEnabled(True)
            self.ctx.account.set_api_key(key)
            self.ctx.settings.set("onboarding.done", True)
            self.ctx.toast("You're connected. Enjoy NovaTube!", "success")
            self.ctx.notifications.start(2000)
            self.ctx.router.navigate("home")

        def failed(exc) -> None:
            self.go.setEnabled(True)
            self.status.setText(f"✗ {friendly_message(exc)}")

        self.ctx.run(self.ctx.youtube.test_api_key, key, on_done=ok, on_error=failed, owner=self)

    def _demo(self) -> None:
        if self.ctx.demo:
            self.ctx.router.navigate("home")
            return
        args = [a for a in sys.argv[1:] if a != "--demo"] + ["--demo"]
        program = sys.executable
        if not getattr(sys, "frozen", False):
            args = [sys.argv[0]] + args
        result = QProcess.startDetached(program, args)
        started = result[0] if isinstance(result, tuple) else bool(result)
        if started:
            QApplication.quit()
        else:
            self.ctx.toast("Couldn't start demo mode. Run NovaTube with --demo.", "error")
