"""Google account state: OAuth client configuration, tokens, profile and API key."""
from __future__ import annotations

import logging
import threading
import time
from typing import Any, Callable

from PySide6.QtCore import QObject, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices

from novatube.app.settings import Settings
from novatube.services.authentication import oauth
from novatube.services.authentication.secrets import SecretStore
from novatube.services.http import HttpClient, NetworkError
from novatube.services.tasks import TaskRunner
from novatube.services.youtube.errors import AuthExpiredError

log = logging.getLogger(__name__)

K_API_KEY = "youtube_api_key"
K_CLIENT_SECRET = "oauth_client_secret"
K_REFRESH = "oauth_refresh_token"


class AccountManager(QObject):
    """Thread-safe token provider (used by API workers) plus sign-in/out orchestration."""

    state_changed = Signal()          # signed in/out or profile updated
    sign_in_failed = Signal(str)
    api_key_changed = Signal()
    _open_url = Signal(str)           # worker -> UI thread hand-off for opening the browser
    _signed_out = Signal()            # always delivered on the UI thread

    def __init__(self, secrets: SecretStore, settings: Settings, http: HttpClient, tasks: TaskRunner,
                 parent: QObject | None = None):
        super().__init__(parent)
        self.secrets = secrets
        self.settings = settings
        self.http = http
        self.tasks = tasks
        self._lock = threading.Lock()
        self._access_token: str | None = None
        self._expires_at = 0.0
        self._refresh_token = secrets.get(K_REFRESH) or ""
        self._api_key = secrets.get(K_API_KEY) or ""
        self._flow: oauth.LoopbackFlow | None = None
        self.profile_fetcher: Callable[[], dict[str, Any]] | None = None
        self.on_signed_out: list[Callable[[], None]] = []
        self._open_url.connect(self._open_url_on_ui_thread, Qt.ConnectionType.QueuedConnection)
        self._signed_out.connect(self._handle_signed_out, Qt.ConnectionType.QueuedConnection)

    # ------------------------------------------------------------------ configuration
    @property
    def client_id(self) -> str:
        return self.settings.get("account.client_id", "") or ""

    @property
    def client_secret(self) -> str:
        return self.secrets.get(K_CLIENT_SECRET) or ""

    def set_client(self, client_id: str, client_secret: str) -> None:
        self.settings.set("account.client_id", client_id.strip())
        self.secrets.set(K_CLIENT_SECRET, client_secret.strip())
        self.state_changed.emit()

    def import_client_file(self, text: str) -> None:
        client = oauth.parse_client_json(text)
        self.set_client(client.client_id, client.client_secret)

    def is_configured(self) -> bool:
        return bool(self.client_id and self.client_secret)

    def api_key(self) -> str:
        return self._api_key

    def set_api_key(self, key: str) -> None:
        self._api_key = key.strip()
        self.secrets.set(K_API_KEY, self._api_key)
        self.api_key_changed.emit()

    # ------------------------------------------------------------------ token provider
    def is_signed_in(self) -> bool:
        return bool(self._refresh_token)

    def get_access_token(self) -> str | None:
        with self._lock:
            if not self._refresh_token:
                return None
            if self._access_token and self._expires_at - 60 > time.time():
                return self._access_token
            client = oauth.OAuthClient(self.client_id, self.client_secret)
            try:
                tokens = oauth.refresh_tokens(self.http, client, self._refresh_token)
            except NetworkError:
                raise
            except oauth.OAuthError as exc:
                log.warning("Token refresh failed: %s", exc)
                if str(exc) in ("invalid_grant", "unauthorized_client", "invalid_client"):
                    self._clear_tokens_locked()
                    self._emit_signed_out()
                raise AuthExpiredError() from exc
            self._access_token = tokens.access_token
            self._expires_at = tokens.expires_at
            if tokens.refresh_token and tokens.refresh_token != self._refresh_token:
                self._refresh_token = tokens.refresh_token
                self.secrets.set(K_REFRESH, tokens.refresh_token)
            return self._access_token

    def invalidate(self) -> None:
        with self._lock:
            self._access_token = None
            self._expires_at = 0.0

    # ------------------------------------------------------------------ profile
    @property
    def profile(self) -> dict[str, Any]:
        return self.settings.get("account.profile", {}) or {}

    def refresh_profile(self) -> None:
        if not self.is_signed_in() or self.profile_fetcher is None:
            return

        def done(profile: dict[str, Any]) -> None:
            self.settings.set("account.profile", profile)
            self.state_changed.emit()

        self.tasks.submit(self.profile_fetcher, on_done=done,
                          on_error=lambda exc: log.info("Profile fetch failed: %s", exc), owner=self)

    # ------------------------------------------------------------------ sign-in flow
    def sign_in(self) -> None:
        if not self.is_configured():
            self.sign_in_failed.emit("Add your OAuth client ID and secret in Settings → Account first.")
            return
        if self._flow is not None:
            return
        client = oauth.OAuthClient(self.client_id, self.client_secret)
        flow = oauth.LoopbackFlow(client, self.http, open_browser=self._open_browser_threadsafe)
        self._flow = flow

        def done(tokens: oauth.TokenSet) -> None:
            self._flow = None
            with self._lock:
                self._refresh_token = tokens.refresh_token
                self._access_token = tokens.access_token
                self._expires_at = tokens.expires_at
            self.secrets.set(K_REFRESH, tokens.refresh_token)
            self.state_changed.emit()
            self.refresh_profile()

        def failed(exc: BaseException) -> None:
            self._flow = None
            if isinstance(exc, oauth.OAuthCancelled):
                self.sign_in_failed.emit("Sign-in was cancelled.")
            else:
                self.sign_in_failed.emit(f"Sign-in failed: {exc}")

        self.tasks.submit(flow.run, on_done=done, on_error=failed, owner=self)

    def sign_in_in_progress(self) -> bool:
        return self._flow is not None

    def cancel_sign_in(self) -> None:
        if self._flow is not None:
            self._flow.cancel_event.set()

    def _open_url_on_ui_thread(self, url: str) -> None:
        QDesktopServices.openUrl(QUrl(url))

    def _open_browser_threadsafe(self, url: str) -> None:
        # Called from the worker thread; QDesktopServices must run on the UI thread.
        self._open_url.emit(url)

    def sign_out(self) -> None:
        token = self._refresh_token
        with self._lock:
            self._clear_tokens_locked()
        if token:
            self.tasks.submit(oauth.revoke_token, self.http, token)
        self._emit_signed_out()

    def _clear_tokens_locked(self) -> None:
        self._refresh_token = ""
        self._access_token = None
        self._expires_at = 0.0
        self.secrets.delete(K_REFRESH)

    def _emit_signed_out(self) -> None:
        self._signed_out.emit()

    def _handle_signed_out(self) -> None:
        self.settings.set("account.profile", {})
        for callback in list(self.on_signed_out):
            try:
                callback()
            except Exception:
                log.exception("sign-out callback failed")
        try:
            self.state_changed.emit()
        except RuntimeError:
            pass
