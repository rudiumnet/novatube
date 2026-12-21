"""Watch history and search history (both stored only on this computer)."""
from __future__ import annotations

from datetime import date, datetime, timedelta

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QVBoxLayout, QWidget

from novatube.services.youtube import parsing
from novatube.services.youtube.models import Video
from novatube.ui.components.cards import VideoRow
from novatube.ui.components.common import (
    Button, IconButton, SegmentedControl, StateView, ToggleSwitch, clear_layout, label,
)
from novatube.ui.pages.base import ScrollPage
from novatube.ui.pages.playlists import confirm
from novatube.ui.themes import fonts

PAGE = 60


def day_label(ts: float) -> str:
    d = datetime.fromtimestamp(ts).date()
    today = date.today()
    if d == today:
        return "Today"
    if d == today - timedelta(days=1):
        return "Yesterday"
    if d > today - timedelta(days=7):
        return d.strftime("%A")
    return f"{d.strftime('%B')} {d.day}, {d.year}"


class HistoryPage(ScrollPage):
    title = "History"
    route = "history"

    def __init__(self, ctx, parent: QWidget | None = None):
        super().__init__(ctx, parent, spacing=14)
        header = QHBoxLayout()
        title = QLabel("History")
        title.setFont(fonts.display_font(32))
        header.addWidget(title)
        header.addStretch(1)
        self.mode = SegmentedControl([("watch", "Watch history"), ("search", "Search history")], "watch")
        self.mode.changed.connect(lambda _v: self.render())
        header.addWidget(self.mode)
        self.content.addLayout(header)
        tools = QHBoxLayout()
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Search your history")
        self.filter.setMaximumWidth(380)
        self.filter.textChanged.connect(lambda _t: self.render())
        tools.addWidget(self.filter)
        tools.addStretch(1)
        tools.addWidget(label("Pause watch history", "secondary"))
        self.pause = ToggleSwitch(bool(ctx.settings.get("history.paused")))
        self.pause.toggled.connect(self._pause)
        tools.addWidget(self.pause)
        tools.addSpacing(12)
        self.clear_btn = Button("Clear all", "danger", "trash", size="sm")
        self.clear_btn.clicked.connect(self._clear)
        tools.addWidget(self.clear_btn)
        self.content.addLayout(tools)
        self.content.addWidget(label("History lives only in NovaTube on this PC — it isn't your YouTube account history "
                                     "(YouTube's API doesn't provide that).", "muted"))
        self.list = QVBoxLayout()
        self.list.setSpacing(4)
        self.content.addLayout(self.list)
        self.state = StateView()
        self.content.addWidget(self.state)
        self.more = Button("Show more", "outline", "chevron-down")
        self.more.clicked.connect(self._more)
        self.content.addWidget(self.more, 0, Qt.AlignmentFlag.AlignHCenter)
        self.content.addStretch(1)
        self._shown = 0
        ctx.library.history_changed.connect(self._changed)
        ctx.library.search_history_changed.connect(self._changed)

    def on_enter(self, params) -> None:
        super().on_enter(params)
        if params.get("tab") == "search":
            self.mode.set_value("search")
        self.render()

    def refresh(self) -> None:
        self.render()

    def _changed(self) -> None:
        if self.isVisible():
            self.render()

    def render(self) -> None:
        clear_layout(self.list)
        self._shown = 0
        self._last_day = ""
        if self.mode.value() == "search":
            self._render_searches()
        else:
            self._more()

    def _more(self) -> None:
        entries = self.ctx.library.history(PAGE, self._shown, self.filter.text())
        if not entries and self._shown == 0:
            self.state.show_empty("history", "No watch history" if not self.filter.text() else "Nothing found",
                                  "Videos you watch in NovaTube show up here, with your progress.")
            self.state.show()
            self.more.hide()
            return
        self.state.hide()
        for entry in entries:
            day = day_label(entry.watched_at)
            if day != self._last_day:
                self._last_day = day
                heading = QLabel(day)
                heading.setFont(fonts.ui_font(18, QFont.Weight.Bold))
                heading.setContentsMargins(6, 12, 0, 2)
                self.list.addWidget(heading)
            video = Video.from_dict(entry.data) if entry.data else Video(id=entry.video_id, title=entry.title,
                                                                          channel_title=entry.channel_title)
            row = VideoRow(self.ctx, video, 200, progress=1.0 if entry.completed else entry.progress, removable=True,
                           remove_tooltip="Remove from history")
            row.removed.connect(lambda v: self.ctx.library.remove_history(v.id))
            self.list.addWidget(row)
        self._shown += len(entries)
        self.more.setVisible(len(entries) == PAGE)

    def _render_searches(self) -> None:
        self.more.hide()
        text = self.filter.text().lower()
        entries = [e for e in self.ctx.library.search_history_entries(300) if text in e[0].lower()]
        if not entries:
            self.state.show_empty("search", "No search history", "Searches you make in NovaTube appear here.")
            self.state.show()
            return
        self.state.hide()
        for query, when, count in entries:
            row = QHBoxLayout()
            btn = Button(query, "ghost", "search")
            btn.setStyleSheet("QPushButton { text-align: left; font-size: 15px; }")
            btn.clicked.connect(lambda _=False, q=query: self.ctx.search(q))
            row.addWidget(btn, 1)
            row.addWidget(label(f"{count}× · {parsing.relative_time(_iso(when))}", "muted"))
            remove = IconButton("close", "Remove", 30, 16)
            remove.clicked.connect(lambda _=False, q=query: self.ctx.library.remove_search(q))
            row.addWidget(remove)
            holder = QWidget()
            holder.setLayout(row)
            self.list.addWidget(holder)

    def _pause(self, paused: bool) -> None:
        self.ctx.settings.set("history.paused", paused)
        self.ctx.toast("Watch history paused" if paused else "Watch history resumed")

    def _clear(self) -> None:
        if self.mode.value() == "search":
            if confirm(self.window(), "Clear search history", "Delete all of your NovaTube search history?"):
                self.ctx.library.clear_search_history()
        elif confirm(self.window(), "Clear watch history", "Delete all of your NovaTube watch history and resume positions?"):
            self.ctx.library.clear_history()


def _iso(ts: float) -> str:
    from datetime import timezone

    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()
