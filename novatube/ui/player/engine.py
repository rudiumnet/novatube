"""The YouTube IFrame player hosted in Qt WebEngine, and the JS <-> Python bridge.

Compliance notes:
* The player page is loaded with base URL https://<APP_ID>/, so Chromium sends
  ``Referer: https://<APP_ID>/`` to youtube.com — the identification YouTube's Required
  Minimum Functionality asks of embedded-player clients.
* Nothing is drawn over the video: NovaTube's controls live outside the web view.
* Only documented IFrame API functions and player parameters are used. Ads, restrictions and
  YouTube's own player behaviour are left untouched.
"""
from __future__ import annotations

import json
import logging

from PySide6.QtCore import QFile, QObject, Qt, QUrl, Signal, Slot
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import (
    QWebEnginePage, QWebEngineProfile, QWebEngineSettings, QWebEngineUrlRequestInterceptor,
)
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication

from novatube.app import config

log = logging.getLogger(__name__)

_profile: QWebEngineProfile | None = None


class _Interceptor(QWebEngineUrlRequestInterceptor):
    """Blocks requests to our own pseudo-origin (favicon lookups etc.) so no DNS query leaves the PC."""

    def interceptRequest(self, info) -> None:  # noqa: N802 (Qt API)
        if info.requestUrl().host() == config.APP_ID:
            info.block(True)


def player_profile() -> QWebEngineProfile:
    """Persistent profile for the embedded player (cookies such as consent, HTTP cache)."""
    global _profile
    if _profile is None:
        storage = str(config.web_profile_dir())
        # Parented to the application so Qt tears it down after every page that uses it.
        _profile = QWebEngineProfile("novatube-player", QApplication.instance())
        _profile.setPersistentStoragePath(storage)
        _profile.setCachePath(storage + "/cache")
        _profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.DiskHttpCache)
        _profile.setHttpCacheMaximumSize(150 * 1024 * 1024)
        _profile.setPersistentCookiesPolicy(QWebEngineProfile.PersistentCookiesPolicy.AllowPersistentCookies)
        interceptor = _Interceptor(_profile)
        _profile.setUrlRequestInterceptor(interceptor)
        _profile._nova_interceptor = interceptor  # keep a Python reference alive
    return _profile


class PlayerBridge(QObject):
    """Receives events from the page (called from JavaScript via QWebChannel)."""

    js_ready = Signal()
    api_ready = Signal()
    api_failed = Signal(str)
    ready = Signal()
    state = Signal(int)
    error = Signal(int)
    progress = Signal(float, float, float)
    rates = Signal(list)
    rate = Signal(float)

    @Slot()
    def jsReady(self) -> None:  # noqa: N802 (called from JS)
        self.js_ready.emit()

    @Slot()
    def apiReady(self) -> None:  # noqa: N802
        self.api_ready.emit()

    @Slot(str)
    def apiFailed(self, reason: str) -> None:  # noqa: N802
        self.api_failed.emit(reason)

    @Slot()
    def onReady(self) -> None:  # noqa: N802
        self.ready.emit()

    @Slot(int)
    def onState(self, value: int) -> None:  # noqa: N802
        self.state.emit(int(value))

    @Slot(int)
    def onError(self, code: int) -> None:  # noqa: N802
        self.error.emit(int(code))

    @Slot(float, float, float)
    def onProgress(self, current: float, duration: float, loaded: float) -> None:  # noqa: N802
        self.progress.emit(float(current), float(duration), float(loaded))

    @Slot(str)
    def onRates(self, payload: str) -> None:  # noqa: N802
        try:
            values = [float(v) for v in json.loads(payload)]
        except (ValueError, TypeError):
            values = [1.0]
        self.rates.emit(values or [1.0])

    @Slot(float)
    def onRate(self, value: float) -> None:  # noqa: N802
        self.rate.emit(float(value))


class PlayerPage(QWebEnginePage):
    """Keeps the player page in place: links leaving it open in the system browser."""

    def acceptNavigationRequest(self, url: QUrl, nav_type, is_main_frame: bool) -> bool:  # noqa: N802
        if is_main_frame and url.scheme() in ("http", "https") and url.host() != config.APP_ID:
            QDesktopServices.openUrl(url)
            return False
        return True

    def createWindow(self, _type):  # noqa: N802 - e.g. the YouTube logo or an ad click-through
        page = QWebEnginePage(self.profile(), self)

        def opened(url: QUrl) -> None:
            if url.isValid() and url.scheme() in ("http", "https"):
                QDesktopServices.openUrl(url)
            page.deleteLater()

        page.urlChanged.connect(opened)
        return page

    def javaScriptConsoleMessage(self, level, message, line, source) -> None:  # noqa: N802
        log.debug("player js [%s:%s] %s", source, line, message)


def _template() -> str:
    html = config.resource_path("player", "player.html").read_text("utf-8")
    channel_js = QFile(":/qtwebchannel/qwebchannel.js")
    script = ""
    if channel_js.open(QFile.OpenModeFlag.ReadOnly):
        script = bytes(channel_js.readAll()).decode("utf-8")
        channel_js.close()
    return html.replace("/*QWEBCHANNEL*/", script)


class EngineView(QWebEngineView):
    """QWebEngineView running player.html; exposes a small Python API over ``window.nova``."""

    def __init__(self, background: str, parent=None):
        super().__init__(parent)
        page = PlayerPage(player_profile(), self)
        self.setPage(page)
        s = page.settings()
        s.setAttribute(QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture, False)
        s.setAttribute(QWebEngineSettings.WebAttribute.FullScreenSupportEnabled, False)
        s.setAttribute(QWebEngineSettings.WebAttribute.JavascriptCanOpenWindows, True)
        s.setAttribute(QWebEngineSettings.WebAttribute.LocalStorageEnabled, True)
        s.setAttribute(QWebEngineSettings.WebAttribute.ScrollAnimatorEnabled, False)
        if hasattr(QWebEngineSettings.WebAttribute, "ShowScrollBars"):
            s.setAttribute(QWebEngineSettings.WebAttribute.ShowScrollBars, False)
        page.setBackgroundColor(QColor(background))
        if hasattr(page, "permissionRequested"):  # Qt >= 6.8: deny camera/mic/notifications etc.
            page.permissionRequested.connect(lambda permission: permission.deny())
        elif hasattr(page, "featurePermissionRequested"):
            page.featurePermissionRequested.connect(self._deny_permission)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.bridge = PlayerBridge(self)
        self.channel = QWebChannel(page)
        self.channel.registerObject("bridge", self.bridge)
        page.setWebChannel(self.channel)
        self._ready = False
        self._queue: list[str] = []
        self.bridge.js_ready.connect(self._on_js_ready)
        page.renderProcessTerminated.connect(self._crashed)
        self.crashed_callback = None
        self._load_page()

    def _load_page(self) -> None:
        self._ready = False
        self.setHtml(_template(), QUrl(config.PLAYER_BASE_URL))

    def _deny_permission(self, origin, feature) -> None:
        self.page().setFeaturePermission(origin, feature, QWebEnginePage.PermissionPolicy.PermissionDeniedByUser)

    def _on_js_ready(self) -> None:
        self._ready = True
        queued, self._queue = self._queue, []
        for code in queued:
            self.page().runJavaScript(code)

    def _crashed(self, status, code) -> None:
        log.warning("Player render process ended (%s, %s); reloading", status, code)
        self._load_page()
        if self.crashed_callback is not None:
            self.crashed_callback()

    @property
    def ready(self) -> bool:
        return self._ready

    def js(self, code: str) -> None:
        if self._ready:
            self.page().runJavaScript(code)
        else:
            self._queue.append(code)

    def call(self, fn: str, *args) -> None:
        self.js(f"window.nova && window.nova.{fn}({', '.join(json.dumps(a) for a in args)});")


def shutdown_profile() -> None:
    """Detach the Python request interceptor before interpreter teardown."""
    if _profile is not None:
        try:
            _profile.setUrlRequestInterceptor(None)
        except RuntimeError:
            pass
