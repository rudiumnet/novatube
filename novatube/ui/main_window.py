"""NovaTube's frameless main window: title bar, sidebar, page stack, banners and toasts."""
from __future__ import annotations

import importlib
import logging

from PySide6.QtCore import QByteArray, QEvent, Qt, QTimer
from PySide6.QtWidgets import QApplication, QHBoxLayout, QStackedWidget, QSystemTrayIcon, QVBoxLayout, QWidget

from novatube.app.navigation import Route
from novatube.app.shortcuts import ShortcutManager
from novatube.ui.components.common import Banner
from novatube.ui.components.sidebar import Sidebar
from novatube.ui.components.toast import ToastManager
from novatube.ui.components.top_bar import TopBar
from novatube.ui.pages.base import BasePage
from novatube.ui.themes import icons
from novatube.ui.window.frameless import FramelessGrips, apply_native_effects

log = logging.getLogger(__name__)

PAGES: dict[str, tuple[str, str]] = {
    "setup": ("novatube.ui.pages.setup", "SetupPage"),
    "home": ("novatube.ui.pages.home", "HomePage"),
    "discover": ("novatube.ui.pages.discover", "DiscoverPage"),
    "subscriptions": ("novatube.ui.pages.subscriptions", "SubscriptionsPage"),
    "playlists": ("novatube.ui.pages.playlists", "PlaylistsPage"),
    "playlist": ("novatube.ui.pages.playlists", "PlaylistPage"),
    "watch_later": ("novatube.ui.pages.playlists", "WatchLaterPage"),
    "history": ("novatube.ui.pages.history", "HistoryPage"),
    "liked": ("novatube.ui.pages.liked", "LikedPage"),
    "channel": ("novatube.ui.pages.channel", "ChannelPage"),
    "watch": ("novatube.ui.pages.watch", "WatchPage"),
    "search": ("novatube.ui.pages.search", "SearchPage"),
    "settings": ("novatube.ui.pages.settings", "SettingsPage"),
}
SIDEBAR_ROUTE = {"playlist": "playlists"}


class MainWindow(QWidget):
    def __init__(self, ctx):
        super().__init__(None, Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowMinMaxButtonsHint | Qt.WindowType.WindowSystemMenuHint)
        self.ctx = ctx
        self.setObjectName("Root")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setWindowTitle("NovaTube")
        self.setWindowIcon(icons.app_icon())
        self.setMinimumSize(1000, 660)
        self.pages: dict[str, BasePage] = {}
        self._fullscreen_restore: str | None = None
        self._tray: QSystemTrayIcon | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.top_bar = TopBar(ctx, self)
        root.addWidget(self.top_bar)
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        self.sidebar = Sidebar()
        body.addWidget(self.sidebar)
        self.content = QWidget()
        self.content.setObjectName("Content")
        self.content.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        content_layout = QVBoxLayout(self.content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)
        self.banner_area = QVBoxLayout()
        self.banner_area.setContentsMargins(28, 10, 28, 0)
        self.banner_area.setSpacing(8)
        self.offline_banner = Banner()
        self.stale_banner = Banner()
        self.demo_banner = Banner()
        for b in (self.offline_banner, self.stale_banner, self.demo_banner):
            b.hide()
            self.banner_area.addWidget(b)
        content_layout.addLayout(self.banner_area)
        self.stack = QStackedWidget()
        self.stack.setObjectName("PageStack")
        content_layout.addWidget(self.stack, 1)
        body.addWidget(self.content, 1)
        root.addLayout(body, 1)

        self.grips = FramelessGrips(self)
        self.toasts = ToastManager(self.content)
        ctx.toast_handler = self.toasts.show
        ctx.sign_in_prompt = self.sign_in_prompt

        self.sidebar.navigate.connect(lambda route: ctx.router.navigate(route))
        self.top_bar.menu_clicked.connect(self.toggle_sidebar)
        self.top_bar.search_submitted.connect(self._search)
        ctx.router.navigated.connect(self._on_navigate)
        ctx.network.online_changed.connect(self._online_changed)
        ctx.youtube.events.stale.connect(self._stale_served)
        ctx.account.sign_in_failed.connect(self._sign_in_failed)
        ctx.account.state_changed.connect(self._account_changed)
        ctx.notifications.arrived.connect(self._notifications_arrived)
        self._was_signed_in = ctx.signed_in()

        mode = ctx.settings.get("interface.sidebar_mode", "remember")
        collapsed = {"expanded": False, "collapsed": True}.get(mode, bool(ctx.settings.get("interface.sidebar_collapsed")))
        self.sidebar.set_collapsed(collapsed, animate=False)
        self._user_collapsed = collapsed

        self.shortcuts = ShortcutManager(ctx.settings, self)
        self._register_shortcuts()
        if ctx.demo:
            self.demo_banner.configure("Demo mode: sample Blender open movies, no YouTube API calls. Your library in this "
                                       "mode is temporary.", "info", "info", "Connect to YouTube",
                                       lambda: ctx.router.navigate("setup"), closable=True)
            self.demo_banner.show()
        if not ctx.network.online:
            self._online_changed(False)

    # ------------------------------------------------------------------ startup
    def start(self) -> None:
        if not self.ctx.is_configured():
            self.ctx.router.navigate("setup")
        else:
            self.ctx.router.navigate("home")
            self.ctx.notifications.start()
            if self.ctx.signed_in():
                self.ctx.account.refresh_profile()

    def restore_geometry(self) -> None:
        geometry = self.ctx.settings.get("window.geometry")
        if geometry:
            try:
                self.restoreGeometry(QByteArray.fromBase64(geometry.encode("ascii")))
            except Exception:
                pass
        else:
            screen = QApplication.primaryScreen().availableGeometry()
            w, h = min(1600, int(screen.width() * 0.88)), min(980, int(screen.height() * 0.9))
            self.resize(w, h)
            self.move(screen.center().x() - w // 2, screen.center().y() - h // 2)

    def show_restored(self) -> None:
        if self.ctx.settings.get("window.maximized"):
            self.showMaximized()
        else:
            self.show()
        QTimer.singleShot(0, lambda: apply_native_effects(self))

    # ------------------------------------------------------------------ pages
    def page(self, name: str) -> BasePage:
        page = self.pages.get(name)
        if page is None:
            module_name, class_name = PAGES[name]
            cls = getattr(importlib.import_module(module_name), class_name)
            page = cls(self.ctx)
            self.pages[name] = page
            self.stack.addWidget(page)
        return page

    def _on_navigate(self, route: Route, previous: Route | None) -> None:
        page = self.page(route.name)
        current = self.stack.currentWidget()
        if isinstance(current, BasePage) and current is not page:
            current.on_leave()
        self.stack.setCurrentWidget(page)
        self.sidebar.set_active(SIDEBAR_ROUTE.get(route.name, route.name))
        if route.name == "watch":
            if self.ctx.settings.get("interface.collapse_on_watch", True):
                self.sidebar.set_collapsed(True)
        elif previous is not None and previous.name == "watch" and not self.isFullScreen():
            self.sidebar.set_collapsed(self._user_collapsed)
        if route.name == "search":
            self.top_bar.search.set_query(route.params.get("query", ""), route.params)
        try:
            page.on_enter(route.params)
        except Exception:
            log.exception("Page %s failed to enter", route.name)
            self.ctx.toast("Something went wrong opening this page.", "error")
        self.shortcuts.refresh_scope()

    def current_page(self) -> BasePage | None:
        widget = self.stack.currentWidget()
        return widget if isinstance(widget, BasePage) else None

    def _search(self, query: str, filters: dict) -> None:
        from novatube.services.youtube import parsing

        if parsing.parse_youtube_url(query):  # pasted YouTube links open directly
            self.ctx.open_url(query)
            return
        self.ctx.library.add_search(query)
        self.ctx.search(query, **filters)

    # ------------------------------------------------------------------ chrome
    def toggle_sidebar(self) -> None:
        collapsed = not self.sidebar.collapsed
        self.sidebar.set_collapsed(collapsed)
        if self.ctx.router.current is None or self.ctx.router.current.name != "watch":
            self._user_collapsed = collapsed
            self.ctx.settings.set("interface.sidebar_collapsed", collapsed)

    def set_immersive(self, on: bool) -> None:
        """Fullscreen video: hide all chrome and fill the screen."""
        if on:
            if self.isFullScreen():
                return
            self._fullscreen_restore = "max" if self.isMaximized() else "normal"
            self.top_bar.hide()
            self.sidebar.hide()
            for b in (self.offline_banner, self.stale_banner, self.demo_banner):
                b.setProperty("was_visible", b.isVisible())
                b.hide()
            self.showFullScreen()
        else:
            if not self.isFullScreen() and self._fullscreen_restore is None:
                return
            self.top_bar.show()
            self.sidebar.show()
            for b in (self.offline_banner, self.stale_banner, self.demo_banner):
                if b.property("was_visible"):
                    b.show()
            if self._fullscreen_restore == "max":
                self.showMaximized()
            else:
                self.showNormal()
            self._fullscreen_restore = None
        self.grips.update()

    def toggle_window_fullscreen(self) -> None:
        if self.isFullScreen():
            self.showMaximized() if self._fullscreen_restore == "max" else self.showNormal()
            self._fullscreen_restore = None
        else:
            self._fullscreen_restore = "max" if self.isMaximized() else "normal"
            self.showFullScreen()

    def sign_in_prompt(self, reason: str) -> None:
        if self.ctx.demo:
            self.ctx.toast("Google sign-in isn't available in demo mode.", "info", "Connect to YouTube",
                           lambda: self.ctx.router.navigate("setup"))
            return
        from novatube.ui.dialogs.sign_in import SignInDialog

        SignInDialog(self.ctx, reason, self).exec()

    # ------------------------------------------------------------------ status
    def _online_changed(self, online: bool) -> None:
        if online:
            self.offline_banner.hide()
            self.ctx.toast("You're back online.", "success")
            page = self.current_page()
            if page is not None:
                page.refresh()
        else:
            self.offline_banner.configure("You're offline. NovaTube is showing saved content where it can; "
                                          "playback needs a connection.", "warning", "wifi-off")
            self.offline_banner.show()

    def _stale_served(self, reason: str) -> None:
        text = {
            "offline": "Couldn't reach YouTube — showing saved results.",
            "quota": "Today's YouTube API quota is used up — showing saved results. It resets at midnight Pacific Time.",
        }.get(reason, "YouTube had a problem — showing saved results.")
        self.stale_banner.configure(text, "warning", "wifi-off" if reason == "offline" else "alert")
        self.stale_banner.show()
        QTimer.singleShot(30000, self.stale_banner.hide)
        if reason == "offline":
            self.ctx.network.report_failure()

    def _sign_in_failed(self, message: str) -> None:
        self.ctx.toast(message, "error")

    def _account_changed(self) -> None:
        signed_in = self.ctx.signed_in()
        if signed_in != self._was_signed_in:
            self._was_signed_in = signed_in
            self.ctx.recommendations.invalidate()
            if signed_in:
                self.ctx.toast("Signed in with Google.", "success")
            else:
                self.ctx.toast("Signed out of Google.")
                self.ctx.youtube.clear_account_cache()

    def _notifications_arrived(self, items: list) -> None:
        if not items:
            return
        first = items[0]
        text = f"{first.title}: {first.body}" if len(items) == 1 else f"{len(items)} new uploads from your channels"
        self.ctx.toast(text, "info", "Watch" if len(items) == 1 else "",
                       (lambda: self.ctx.play_id(first.video_id)) if len(items) == 1 else None)
        if self.ctx.settings.get("notifications.desktop") and QSystemTrayIcon.isSystemTrayAvailable():
            if self._tray is None:
                self._tray = QSystemTrayIcon(icons.app_icon(), self)
                self._tray.setToolTip("NovaTube")
                self._tray.messageClicked.connect(self._bring_to_front)
                self._tray.show()
            self._tray.showMessage("NovaTube", text, icons.app_icon(), 6000)

    def _bring_to_front(self) -> None:
        if self.isMinimized():
            self.showNormal()
        self.raise_()
        self.activateWindow()

    bring_to_front = _bring_to_front

    # ------------------------------------------------------------------ shortcuts
    def _register_shortcuts(self) -> None:
        sc = self.shortcuts
        ctx = self.ctx
        sc.register("app.search", self.top_bar.search.focus)
        sc.register("app.search_alt", self.top_bar.search.focus)
        sc.register("app.back", ctx.router.back)
        sc.register("app.forward", ctx.router.forward)
        sc.register("app.toggle_sidebar", self.toggle_sidebar)
        sc.register("app.toggle_theme", lambda: ctx.theme.toggle() if ctx.theme else None)
        sc.register("app.settings", lambda: ctx.router.navigate("settings"))
        sc.register("app.refresh", lambda: self.current_page() and self.current_page().refresh())
        sc.register("app.fullscreen_window", self.toggle_window_fullscreen)

    # ------------------------------------------------------------------ Qt events
    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.grips.update()

    def changeEvent(self, event) -> None:
        if event.type() == QEvent.Type.WindowStateChange:
            self.top_bar.window_state_changed()
            self.grips.update()
            page = self.pages.get("watch")
            if page is not None and hasattr(page, "window_state_changed"):
                page.window_state_changed()
        super().changeEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.BackButton:
            self.ctx.router.back()
        elif event.button() == Qt.MouseButton.ForwardButton:
            self.ctx.router.forward()
        else:
            super().mousePressEvent(event)

    def closeEvent(self, event) -> None:
        watch = self.pages.get("watch")
        if watch is not None and hasattr(watch, "shutdown"):
            watch.shutdown()
        if not self.isFullScreen():
            self.ctx.settings.set("window.maximized", self.isMaximized())
            if not self.isMaximized():
                self.ctx.settings.set("window.geometry", bytes(self.saveGeometry().toBase64()).decode("ascii"))
        if self._tray is not None:
            self._tray.hide()
        super().closeEvent(event)
