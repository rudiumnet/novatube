"""Custom title bar: branding, global search, theme toggle, notifications, account and window controls."""
from __future__ import annotations

import time

from PySide6.QtCore import QEvent, QPoint, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QAbstractButton, QCompleter, QFrame, QHBoxLayout, QLabel, QLineEdit, QMenu, QScrollArea, QSizePolicy,
    QToolButton, QVBoxLayout, QWidget,
)

from novatube.services.youtube import parsing
from novatube.ui.components.common import (
    Avatar, Button, ClampLabel, Divider, IconButton, Popover, SegmentedControl, label, section_label,
)
from novatube.ui.components.menus import add_action, add_header
from novatube.ui.components.thumbnail import Thumbnail
from novatube.ui.themes import fonts, icons
from novatube.ui.themes.theme_manager import theme

DEFAULT_FILTERS: dict[str, str] = {"kind": "all", "published": "", "duration": "", "order": "relevance"}


class Logo(QWidget):
    clicked = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFixedHeight(44)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.compact = False
        self._font = fonts.display_font(30, QFont.Weight.ExtraBold, True)
        fm = QFontMetrics(self._font)
        self._full_width = 44 + fm.horizontalAdvance("NovaTube") + 26
        self.setFixedWidth(self._full_width)
        theme().changed.connect(self.update)

    def set_compact(self, compact: bool) -> None:
        self.compact = compact
        self.setFixedWidth(46 if compact else self._full_width)
        self.update()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()

    def paintEvent(self, _event) -> None:
        t = theme()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.drawPixmap(0, 2, icons.logo_pixmap(40, 2.0))
        if self.compact:
            return
        p.setFont(self._font)
        fm = QFontMetrics(self._font)
        x = 44
        baseline = int(self.height() / 2 + fm.capHeight() / 2)
        p.setPen(QColor(t.palette.wordmark))
        p.drawText(x, baseline, "Nova")
        x += fm.horizontalAdvance("Nova")
        p.setPen(QColor(t.palette.accent))
        p.drawText(x, baseline, "Tube")
        x += fm.horizontalAdvance("Tube") + 4
        for i in range(2):
            path = QPainterPath()
            sx = x + i * 7
            path.moveTo(sx + 8, 10)
            path.lineTo(sx + 11.5, 10)
            path.lineTo(sx + 3.5, 34)
            path.lineTo(sx, 34)
            path.closeSubpath()
            p.fillPath(path, t.accent(0.55 - i * 0.2))


class ThemeToggle(QAbstractButton):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFixedSize(86, 40)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Switch between dark and light theme")
        self.clicked.connect(lambda: theme().toggle())
        theme().changed.connect(self.update)

    def paintEvent(self, _event) -> None:
        t = theme()
        pal = t.palette
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(QPen(t.accent(0.65), 1.2))
        p.setBrush(QColor(pal.input_bg))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        active_left = t.is_dark
        knob = QRectF(r.left() + 3, r.top() + 3, r.height() - 6, r.height() - 6)
        if not active_left:
            knob.moveRight(r.right() - 3)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(pal.accent))
        p.drawEllipse(knob)
        moon_color = pal.on_accent if active_left else pal.text_secondary
        sun_color = pal.on_accent if not active_left else pal.text_secondary
        p.drawPixmap(int(r.left() + 3 + (r.height() - 6) / 2 - 10), int(r.center().y() - 10), icons.pixmap("moon", moon_color, 20))
        p.drawPixmap(int(r.right() - 3 - (r.height() - 6) / 2 - 10), int(r.center().y() - 10), icons.pixmap("sun", sun_color, 20))


class BadgeButton(IconButton):
    def __init__(self, icon_name: str, tooltip: str, parent: QWidget | None = None):
        super().__init__(icon_name, tooltip, 42, 24, role="text", parent=parent)
        self.count = 0

    def set_count(self, count: int) -> None:
        self.count = count
        self.update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self.count <= 0:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        text = "9+" if self.count > 9 else str(self.count)
        f = fonts.ui_font(10, QFont.Weight.Bold)
        p.setFont(f)
        w = max(16, QFontMetrics(f).horizontalAdvance(text) + 8)
        r = QRectF(self.width() - w - 3, 4, w, 16)
        p.setPen(QPen(QColor(theme().palette.bg_deep), 2))
        p.setBrush(QColor(theme().palette.accent))
        p.drawRoundedRect(r, 8, 8)
        p.setPen(QColor("#FFFFFF"))
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, text)


class WindowButton(QToolButton):
    def __init__(self, icon_name: str, tooltip: str, close: bool = False, parent: QWidget | None = None):
        super().__init__(parent)
        self._icon_name = icon_name
        self._close = close
        self._hover = False
        self.setFixedSize(46, 34)
        self.setToolTip(tooltip)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        theme().changed.connect(self.update)

    def set_icon_name(self, name: str) -> None:
        self._icon_name = name
        self.update()

    def enterEvent(self, event) -> None:
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, _event) -> None:
        pal = theme().palette
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = pal.text_secondary
        if self._hover:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#E81123") if self._close else QColor(pal.card_hover))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(2, 2, -2, -2), 8, 8)
            color = "#FFFFFF" if self._close else pal.text
        p.drawPixmap(int(self.width() / 2 - 8), int(self.height() / 2 - 8), icons.pixmap(self._icon_name, color, 16, 2.0, 1.8))


# ---------------------------------------------------------------------------- search
class SearchFilters(Popover):
    applied = Signal(dict)

    def __init__(self, filters: dict[str, str], parent: QWidget | None = None):
        super().__init__(parent, width=470)
        self.body.addWidget(label("Search filters", "h3"))
        self.controls: dict[str, SegmentedControl] = {}
        groups = [
            ("kind", "Type", [("all", "All"), ("video", "Videos"), ("channel", "Channels"), ("playlist", "Playlists")]),
            ("published", "Upload date", [("", "Any time"), ("hour", "Last hour"), ("today", "Today"), ("week", "This week"),
                                          ("month", "This month"), ("year", "This year")]),
            ("duration", "Duration", [("", "Any"), ("short", "Under 4 min"), ("medium", "4–20 min"), ("long", "Over 20 min")]),
            ("order", "Sort by", [("relevance", "Relevance"), ("date", "Upload date"), ("viewCount", "View count"), ("rating", "Rating")]),
        ]
        for key, title, options in groups:
            self.body.addWidget(section_label(title))
            control = SegmentedControl(options, filters.get(key, DEFAULT_FILTERS[key]))
            if key == "published":
                control.layout().setSpacing(5)
            self.controls[key] = control
            self.body.addWidget(control)
        self.controls["duration"].changed.connect(lambda v: v and self.controls["kind"].set_value("video"))
        self.body.addWidget(label("Duration and upload date apply to videos only.", "muted"))
        row = QHBoxLayout()
        reset = Button("Reset", "ghost")
        reset.clicked.connect(self._reset)
        apply = Button("Apply", "primary")
        apply.clicked.connect(self._apply)
        row.addWidget(reset)
        row.addStretch(1)
        row.addWidget(apply)
        self.body.addLayout(row)

    def _reset(self) -> None:
        for key, control in self.controls.items():
            control.set_value(DEFAULT_FILTERS[key])

    def _apply(self) -> None:
        self.applied.emit({k: c.value() for k, c in self.controls.items()})
        self.hide()


class SearchBar(QFrame):
    submitted = Signal(str, dict)

    def __init__(self, ctx, parent: QWidget | None = None):
        super().__init__(parent)
        self.ctx = ctx
        self.setObjectName("SearchBox")
        self.setFixedHeight(46)
        self.setMinimumWidth(260)
        self.setMaximumWidth(720)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.filters = dict(DEFAULT_FILTERS)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 0, 6, 0)
        layout.setSpacing(8)
        self.icon = QLabel()
        layout.addWidget(self.icon)
        self.edit = QLineEdit()
        self.edit.setObjectName("SearchInput")
        self.edit.setPlaceholderText("Search on NovaTube…")
        self.edit.setClearButtonEnabled(False)
        layout.addWidget(self.edit, 1)
        self.clear_btn = IconButton("close", "Clear", 30, 16)
        self.clear_btn.hide()
        self.clear_btn.clicked.connect(lambda: (self.edit.clear(), self.edit.setFocus()))
        layout.addWidget(self.clear_btn)
        self.filter_btn = BadgeButton("filter", "Search filters")
        self.filter_btn.setFixedSize(38, 38)
        self.filter_btn.clicked.connect(self._open_filters)
        layout.addWidget(self.filter_btn)

        self.model = QStandardItemModel(self)
        self.completer = QCompleter(self.model, self)
        self.completer.setCompletionMode(QCompleter.CompletionMode.UnfilteredPopupCompletion)
        self.completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.completer.setWidget(self.edit)
        self.completer.setMaxVisibleItems(10)
        popup = self.completer.popup()
        popup.setObjectName("SearchPopup")
        self.completer.activated[str].connect(self._completion_chosen)
        self._suggest_timer = QTimer(self, singleShot=True, interval=170)
        self._suggest_timer.timeout.connect(self._fetch_online)
        self._last_submit = (0.0, "")
        self._typing_generation = 0

        self.edit.textEdited.connect(self._edited)
        self.edit.textChanged.connect(lambda t: self.clear_btn.setVisible(bool(t)))
        self.edit.returnPressed.connect(lambda: self.submit(self.edit.text()))
        self.edit.installEventFilter(self)
        theme().changed.connect(self._refresh_icon)
        self._refresh_icon()

    def _refresh_icon(self) -> None:
        self.icon.setPixmap(theme().pixmap("search", "text_secondary", 20))
        self._icons = {"history": theme().icon("history", "text_muted", 16), "search": theme().icon("search", "text_muted", 16)}

    def eventFilter(self, obj, event) -> bool:
        if obj is self.edit:
            if event.type() == QEvent.Type.FocusIn:
                self.setProperty("focused", True)
                self.style().unpolish(self)
                self.style().polish(self)
                if not self.edit.text():
                    self._show_items(self.ctx.library.search_history("", 8), [])
            elif event.type() == QEvent.Type.FocusOut:
                self.setProperty("focused", False)
                self.style().unpolish(self)
                self.style().polish(self)
        return False

    def focus(self) -> None:
        self.edit.setFocus()
        self.edit.selectAll()

    def set_query(self, text: str, filters: dict[str, str] | None = None) -> None:
        self.edit.setText(text)
        if filters is not None:
            self.filters = {k: filters.get(k, v) for k, v in DEFAULT_FILTERS.items()}
            self._update_filter_badge()

    def _update_filter_badge(self) -> None:
        active = sum(1 for k, v in self.filters.items() if v != DEFAULT_FILTERS[k])
        self.filter_btn.set_count(active)

    def _open_filters(self) -> None:
        pop = SearchFilters(self.filters, self.window())
        pop.applied.connect(self._filters_applied)
        pop.show_at(self.filter_btn, "bottom-right")

    def _filters_applied(self, filters: dict) -> None:
        self.filters = filters
        self._update_filter_badge()
        if self.edit.text().strip():
            self.submit(self.edit.text(), force=True)

    # ------------------------------------------------------------------ suggestions
    def _edited(self, text: str) -> None:
        self._typing_generation += 1
        history = self.ctx.library.search_history(text, 4) if text else self.ctx.library.search_history("", 8)
        self._show_items(history, [])
        if text.strip() and self.ctx.settings.get("search.suggestions_online", True):
            self._suggest_timer.start()

    def _fetch_online(self) -> None:
        text = self.edit.text()
        generation = self._typing_generation
        if not text.strip():
            return

        def done(suggestions: list[str]) -> None:
            if generation != self._typing_generation or not self.edit.hasFocus():
                return
            self._show_items(self.ctx.library.search_history(text, 4), suggestions)

        self.ctx.run(self.ctx.youtube.suggestions, text, on_done=done, on_error=lambda _e: None, owner=self)

    def _show_items(self, history: list[str], online: list[str]) -> None:
        self.model.clear()
        seen = set()
        for kind, items in (("history", history), ("search", online)):
            for text in items:
                key = text.lower()
                if key in seen:
                    continue
                seen.add(key)
                item = QStandardItem(self._icons[kind], text)
                item.setEditable(False)
                self.model.appendRow(item)
                if self.model.rowCount() >= 10:
                    break
        if self.model.rowCount() and self.edit.hasFocus():
            self.completer.complete(self.rect().adjusted(0, 4, 0, 4))
        else:
            self.completer.popup().hide()

    def _completion_chosen(self, text: str) -> None:
        self.edit.setText(text)
        self.submit(text)

    def submit(self, text: str, force: bool = False) -> None:
        query = " ".join(text.split())
        if not query:
            return
        now = time.time()
        if not force and self._last_submit[1] == query and now - self._last_submit[0] < 0.6:
            return
        self._last_submit = (now, query)
        self.completer.popup().hide()
        self.submitted.emit(query, dict(self.filters))


# ---------------------------------------------------------------------------- notifications
class NotificationsPopover(Popover):
    def __init__(self, ctx, parent: QWidget | None = None):
        super().__init__(parent, width=400)
        self.ctx = ctx
        header = QHBoxLayout()
        header.addWidget(label("Notifications", "h3"))
        header.addStretch(1)
        read = Button("Mark all read", "link", size="sm")
        read.clicked.connect(self._mark_all)
        header.addWidget(read)
        settings_btn = IconButton("settings", "Notification settings", 30, 18)
        settings_btn.clicked.connect(lambda: (self.hide(), ctx.router.navigate("settings", section="notifications")))
        header.addWidget(settings_btn)
        self.body.addLayout(header)
        self.body.addWidget(Divider())
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setProperty("transparent", True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        holder = QWidget()
        self.list = QVBoxLayout(holder)
        self.list.setContentsMargins(0, 0, 0, 0)
        self.list.setSpacing(2)
        scroll.setWidget(holder)
        items = ctx.notifications.list(40)
        if not items:
            empty = label("You're all caught up.\n\nFollow or subscribe to channels and NovaTube will list their new "
                          "uploads here (checked from public channel feeds, no quota used).", "secondary", wrap=True)
            self.list.addWidget(empty)
            scroll.setFixedHeight(150)
        else:
            for n in items:
                self.list.addWidget(self._row(n))
            scroll.setFixedHeight(min(460, 76 * len(items) + 8))
        self.list.addStretch(1)
        self.body.addWidget(scroll)
        refresh = Button("Check for new uploads now", "ghost", "refresh", size="sm")
        refresh.clicked.connect(lambda: (ctx.notifications.check_uploads(), ctx.toast("Checking your channels for new uploads…")))
        self.body.addWidget(refresh, 0, Qt.AlignmentFlag.AlignLeft)

    def _mark_all(self) -> None:
        self.ctx.notifications.mark_all_read()
        self.hide()

    def _row(self, n) -> QWidget:
        row = _NotificationRow(self.ctx, n)
        row.activated.connect(lambda: self._open(n))
        return row

    def _open(self, n) -> None:
        self.ctx.notifications.mark_read(n.id)
        self.hide()
        if n.kind == "upload" and n.video_id:
            self.ctx.play_id(n.video_id)


class _NotificationRow(QFrame):
    activated = Signal()

    def __init__(self, ctx, n, parent: QWidget | None = None):
        super().__init__(parent)
        self.n = n
        self._hover = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(10)
        dot = QLabel()
        dot.setFixedWidth(8)
        if not n.read:
            dot.setPixmap(_dot_pixmap())
        layout.addWidget(dot)
        if n.thumbnail:
            thumb = Thumbnail(ctx, 8)
            thumb.setFixedSize(104, 58)
            thumb.set_url(n.thumbnail, n.video_id)
            thumb.clicked.connect(self.activated)
            layout.addWidget(thumb)
        text = QVBoxLayout()
        text.setSpacing(1)
        title = QLabel(n.title)
        title.setFont(fonts.ui_font(13, QFont.Weight.DemiBold))
        text.addWidget(title)
        body = ClampLabel(n.body, 2, fonts.ui_font(13), role="text_secondary")
        text.addWidget(body)
        when = label(parsing.relative_time(_iso(n.created_at)), "muted")
        text.addWidget(when)
        layout.addLayout(text, 1)
        self.setFixedHeight(74)

    def enterEvent(self, event) -> None:
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.activated.emit()

    def paintEvent(self, event) -> None:
        if self._hover:
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme().palette.card_hover))
            p.drawRoundedRect(QRectF(self.rect()), 10, 10)
        super().paintEvent(event)


def _dot_pixmap():
    from PySide6.QtGui import QPixmap

    pm = QPixmap(16, 16)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(theme().palette.accent))
    p.drawEllipse(QRectF(4, 4, 8, 8))
    p.end()
    pm.setDevicePixelRatio(2.0)
    return pm


def _iso(ts: float) -> str:
    from datetime import datetime, timezone

    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()


# ---------------------------------------------------------------------------- top bar
class TopBar(QFrame):
    menu_clicked = Signal()
    search_submitted = Signal(str, dict)

    def __init__(self, ctx, window: QWidget, parent: QWidget | None = None):
        super().__init__(parent)
        self.ctx = ctx
        self.win = window
        self.setObjectName("TopBar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setFixedHeight(70)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 0, 8, 0)
        layout.setSpacing(6)

        self.menu_btn = IconButton("menu", "Collapse or expand the sidebar (Ctrl+B)", 40, 22, role="text")
        self.menu_btn.clicked.connect(self.menu_clicked)
        layout.addWidget(self.menu_btn)
        self.logo = Logo()
        self.logo.clicked.connect(lambda: ctx.router.navigate("home"))
        layout.addWidget(self.logo)
        layout.addSpacing(12)
        self.back_btn = IconButton("arrow-left", "Back (Alt+Left)", 38, 20)
        self.back_btn.clicked.connect(ctx.router.back)
        layout.addWidget(self.back_btn)
        ctx.router.history_changed.connect(self._update_back)
        self._update_back()

        layout.addStretch(1)
        self.search = SearchBar(ctx)
        self.search.submitted.connect(self.search_submitted)
        layout.addWidget(self.search, 6)
        layout.addStretch(1)

        self.theme_toggle = ThemeToggle()
        layout.addWidget(self.theme_toggle)
        layout.addSpacing(6)
        self.bell = BadgeButton("bell", "Notifications")
        self.bell.clicked.connect(self._open_notifications)
        layout.addWidget(self.bell)
        ctx.notifications.changed.connect(self._update_badge)
        self._update_badge()
        self.account = Avatar(ctx, 42, ring=True)
        self.account.setToolTip("Account")
        self.account.clicked.connect(self._account_menu)
        layout.addWidget(self.account)
        ctx.account.state_changed.connect(self._update_account)
        self._update_account()

        layout.addSpacing(10)
        controls = QHBoxLayout()
        controls.setSpacing(0)
        self.min_btn = WindowButton("minimize", "Minimize")
        self.max_btn = WindowButton("maximize", "Maximize")
        self.close_btn = WindowButton("close", "Close", close=True)
        self.min_btn.clicked.connect(window.showMinimized)
        self.max_btn.clicked.connect(self.toggle_maximize)
        self.close_btn.clicked.connect(window.close)
        for b in (self.min_btn, self.max_btn, self.close_btn):
            controls.addWidget(b)
        layout.addLayout(controls)

    # ------------------------------------------------------------------ window dragging
    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            child = self.childAt(event.position().toPoint())
            if child is None or child is self:
                handle = self.win.windowHandle()
                if handle is not None:
                    handle.startSystemMove()
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.childAt(event.position().toPoint()) is None:
            self.toggle_maximize()
            return
        super().mouseDoubleClickEvent(event)

    def toggle_maximize(self) -> None:
        if self.win.isMaximized():
            self.win.showNormal()
        else:
            self.win.showMaximized()

    def window_state_changed(self) -> None:
        maximized = self.win.isMaximized()
        self.max_btn.set_icon_name("restore" if maximized else "maximize")
        self.max_btn.setToolTip("Restore" if maximized else "Maximize")

    # ------------------------------------------------------------------ parts
    def _update_back(self) -> None:
        self.back_btn.setEnabled(self.ctx.router.can_go_back())

    def _update_badge(self) -> None:
        self.bell.set_count(self.ctx.notifications.unread_count())

    def _open_notifications(self) -> None:
        NotificationsPopover(self.ctx, self.window()).show_at(self.bell, "bottom-right")

    def _update_account(self) -> None:
        profile = self.ctx.account.profile if self.ctx.signed_in() else {}
        if profile:
            self.account.set_source(profile.get("avatar", ""), profile.get("title", "Account"))
            self.account.setToolTip(f"Signed in as {profile.get('title', '')}")
        else:
            self.account.set_source("", "")
            self.account.setToolTip("Not signed in — click to sign in with Google")
        self.account._ring = bool(profile)
        self.account.update()

    def _account_menu(self) -> None:
        ctx = self.ctx
        menu = QMenu(self)
        if ctx.demo:
            add_header(menu, "Demo mode")
            add_action(menu, "Connect NovaTube to YouTube…", "key", lambda: ctx.router.navigate("setup"))
        elif ctx.signed_in():
            profile = ctx.account.profile
            add_header(menu, profile.get("title") or "Google account")
            if profile.get("channel_id"):
                add_action(menu, "Your channel", "user", lambda: ctx.open_channel(profile["channel_id"]))
            add_action(menu, "Liked videos", "heart", lambda: ctx.router.navigate("liked"))
            add_action(menu, "Sign out", "logout", ctx.account.sign_out)
        else:
            add_header(menu, "Not signed in")
            if ctx.account.is_configured():
                add_action(menu, "Sign in with Google", "login", ctx.account.sign_in)
            else:
                add_action(menu, "Set up Google sign-in…", "key", lambda: ctx.router.navigate("settings", section="account"))
        menu.addSeparator()
        add_action(menu, "Account & API settings", "settings", lambda: ctx.router.navigate("settings", section="account"))
        menu.exec(self.account.mapToGlobal(QPoint(self.account.width() - 220, self.account.height() + 6)))
