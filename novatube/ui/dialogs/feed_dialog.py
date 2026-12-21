"""Customize the 'For You' feed: interests, categories, source weights and filters."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QFrame, QGridLayout, QHBoxLayout, QLineEdit, QScrollArea, QSlider, QSpinBox, QVBoxLayout,
    QWidget,
)

from novatube.ui.components.common import Button, Divider, IconButton, ToggleSwitch, label, section_label


class FeedCustomizeDialog(QDialog):
    def __init__(self, ctx, parent: QWidget | None = None):
        super().__init__(parent)
        self.ctx = ctx
        s = ctx.settings
        self.setWindowTitle("Customize your feed")
        self.setMinimumSize(620, 640)
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 18)
        root.setSpacing(10)
        root.addWidget(label("Customize For You", "h2"))
        root.addWidget(label("NovaTube builds this feed on your computer from the sources below. "
                             "YouTube's API has no personal home feed, so you decide what goes in.", "secondary", wrap=True))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setProperty("transparent", True)
        body = QWidget()
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 6, 8, 6)
        lay.setSpacing(12)
        scroll.setWidget(body)
        root.addWidget(scroll, 1)

        # Interests
        lay.addWidget(section_label("Interests (keyword searches)"))
        self.interests: list[str] = list(s.get("feed.interests") or [])
        self.chips = QHBoxLayout()
        self.chips.setSpacing(6)
        chip_holder = QWidget()
        chip_holder.setLayout(self.chips)
        lay.addWidget(chip_holder)
        add_row = QHBoxLayout()
        self.new_interest = QLineEdit()
        self.new_interest.setPlaceholderText("Add an interest, e.g. “speedrun”, “synthwave”, “unity devlog”")
        self.new_interest.returnPressed.connect(self._add_interest)
        add_btn = Button("Add", "outline", "plus", size="sm")
        add_btn.clicked.connect(self._add_interest)
        add_row.addWidget(self.new_interest, 1)
        add_row.addWidget(add_btn)
        lay.addLayout(add_row)
        budget_row = QHBoxLayout()
        budget_row.addWidget(label("Interest searches per day", ""))
        self.budget = QSpinBox()
        self.budget.setRange(0, 4)
        self.budget.setValue(int(s.get("feed.interest_searches", 2)))
        budget_row.addWidget(self.budget)
        budget_row.addStretch(1)
        lay.addLayout(budget_row)
        lay.addWidget(label("Each interest search costs 100 of your 10,000 daily API units; results are cached for 12 hours "
                            "and NovaTube rotates through your interests day by day.", "muted", wrap=True))
        self._render_chips()
        lay.addWidget(Divider())

        # Categories
        lay.addWidget(section_label("Trending categories"))
        self.category_grid = QGridLayout()
        self.category_grid.setHorizontalSpacing(16)
        self.category_boxes: dict[str, QCheckBox] = {}
        cat_holder = QWidget()
        cat_holder.setLayout(self.category_grid)
        lay.addWidget(cat_holder)
        self.categories_note = label("Loading categories…", "muted")
        lay.addWidget(self.categories_note)
        ctx.run(ctx.youtube.categories, on_done=self._categories, on_error=self._categories_failed, owner=self)
        lay.addWidget(Divider())

        # Weights
        lay.addWidget(section_label("Mix"))
        self.sliders: dict[str, QSlider] = {}
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        names = {"subscriptions": "Subscriptions & follows", "history": "Channels from your history",
                 "trending": "Trending", "interests": "Your interests"}
        for row, (key, text) in enumerate(names.items()):
            slider = QSlider(Qt.Orientation.Horizontal)
            slider.setRange(0, 100)
            slider.setValue(int(float(s.get(f"feed.weight.{key}", 0.5)) * 100))
            value = label(f"{slider.value()}%", "secondary")
            value.setFixedWidth(42)
            slider.valueChanged.connect(lambda v, l=value: l.setText(f"{v}%"))
            grid.addWidget(label(text), row, 0)
            grid.addWidget(slider, row, 1)
            grid.addWidget(value, row, 2)
            self.sliders[key] = slider
        lay.addLayout(grid)
        lay.addWidget(Divider())

        # Filters
        lay.addWidget(section_label("Filters"))
        self.hide_watched = self._toggle_row(lay, "Hide videos I've finished", s.get("feed.hide_watched"))
        self.hide_shorts = self._toggle_row(lay, "Hide Shorts", s.get("feed.hide_shorts"))
        hidden_v = len(ctx.library.hidden_video_ids())
        hidden_c = len(ctx.library.hidden_channel_ids())
        row = QHBoxLayout()
        row.addWidget(label(f"Hidden: {hidden_v} videos, {hidden_c} channels", "secondary"))
        row.addStretch(1)
        clear = Button("Restore hidden items", "ghost", "refresh", size="sm")
        clear.setEnabled(bool(hidden_v or hidden_c))
        clear.clicked.connect(lambda: (ctx.library.repos.hidden.clear(), ctx.library.hidden_changed.emit(),
                                       clear.setEnabled(False), ctx.toast("Hidden videos and channels restored")))
        row.addWidget(clear)
        lay.addLayout(row)
        lay.addStretch(1)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = Button("Cancel", "ghost")
        cancel.clicked.connect(self.reject)
        save = Button("Save && refresh", "primary")
        save.clicked.connect(self._save)
        buttons.addWidget(cancel)
        buttons.addWidget(save)
        root.addLayout(buttons)

    def _toggle_row(self, layout, text: str, value) -> ToggleSwitch:
        row = QHBoxLayout()
        row.addWidget(label(text))
        row.addStretch(1)
        switch = ToggleSwitch(bool(value))
        row.addWidget(switch)
        layout.addLayout(row)
        return switch

    def _render_chips(self) -> None:
        while self.chips.count():
            item = self.chips.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
        for text in self.interests:
            chip = QFrame()
            chip.setProperty("card", True)
            h = QHBoxLayout(chip)
            h.setContentsMargins(10, 2, 2, 2)
            h.setSpacing(2)
            h.addWidget(label(text))
            remove = IconButton("close", f"Remove {text}", 24, 12)
            remove.clicked.connect(lambda _=False, t=text: self._remove_interest(t))
            h.addWidget(remove)
            self.chips.addWidget(chip)
        if not self.interests:
            self.chips.addWidget(label("No interests yet.", "muted"))
        self.chips.addStretch(1)

    def _add_interest(self) -> None:
        text = " ".join(self.new_interest.text().split())
        if text and text.lower() not in (i.lower() for i in self.interests) and len(self.interests) < 12:
            self.interests.append(text)
            self._render_chips()
        self.new_interest.clear()

    def _remove_interest(self, text: str) -> None:
        self.interests = [i for i in self.interests if i != text]
        self._render_chips()

    def _categories(self, categories) -> None:
        chosen = set(map(str, self.ctx.settings.get("feed.categories") or []))
        usable = [c for c in categories if c.assignable]
        self.categories_note.setText("Trending charts use 1 API unit each. Some categories have no chart in some regions.")
        for i, cat in enumerate(usable):
            box = QCheckBox(cat.title)
            box.setChecked(cat.id in chosen)
            self.category_boxes[cat.id] = box
            self.category_grid.addWidget(box, i // 3, i % 3)

    def _categories_failed(self, exc) -> None:
        self.categories_note.setText(f"Categories unavailable: {exc}")

    def _save(self) -> None:
        s = self.ctx.settings
        s.set("feed.interests", self.interests)
        s.set("feed.interest_searches", self.budget.value())
        if self.category_boxes:
            s.set("feed.categories", [cid for cid, box in self.category_boxes.items() if box.isChecked()][:4])
        for key, slider in self.sliders.items():
            s.set(f"feed.weight.{key}", round(slider.value() / 100, 2))
        s.set("feed.hide_watched", self.hide_watched.isChecked())
        s.set("feed.hide_shorts", self.hide_shorts.isChecked())
        self.ctx.recommendations.invalidate()
        self.accept()
