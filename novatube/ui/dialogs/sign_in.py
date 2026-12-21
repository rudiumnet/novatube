"""Prompt shown when an action needs the user's Google account."""
from __future__ import annotations

from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from novatube.ui.components.common import Button, label
from novatube.ui.themes.theme_manager import theme


class SignInDialog(QDialog):
    def __init__(self, ctx, reason: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.ctx = ctx
        self.setWindowTitle("Sign in to YouTube")
        self.setMinimumWidth(460)
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(12)
        icon = QLabel()
        icon.setPixmap(theme().pixmap("login", "accent_fg", 40))
        root.addWidget(icon)
        root.addWidget(label("This needs your YouTube account", "h2"))
        root.addWidget(label(reason, "secondary", wrap=True))
        explain = ("NovaTube opens Google's sign-in page in your browser. Your password is entered on Google's site "
                   "only — NovaTube receives a revocable access token and stores it in the Windows Credential Manager.")
        root.addWidget(label(explain, "muted", wrap=True))
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = Button("Not now", "ghost")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        if ctx.account.is_configured():
            go = Button("Sign in with Google", "primary", "login")
            go.clicked.connect(self._sign_in)
        else:
            root.addWidget(label("Google sign-in isn't set up yet: add your OAuth client (Desktop app) in Settings → Account.",
                                 "accent", wrap=True))
            go = Button("Open account settings", "primary", "settings")
            go.clicked.connect(self._settings)
        buttons.addWidget(go)
        root.addLayout(buttons)

    def _sign_in(self) -> None:
        self.accept()
        self.ctx.account.sign_in()
        self.ctx.toast("Continue signing in in your browser…")

    def _settings(self) -> None:
        self.accept()
        self.ctx.router.navigate("settings", section="account")
