"""Save-to-playlist and create/rename playlist dialogs."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QDialog, QFrame, QHBoxLayout, QLineEdit, QScrollArea, QTextEdit, QVBoxLayout, QWidget,
)

from novatube.services.youtube.models import Playlist, Video
from novatube.ui.components.common import Button, Divider, Spinner, label, section_label


class _Dialog(QDialog):
    def __init__(self, title: str, parent: QWidget | None = None, width: int = 420):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(width)
        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(22, 20, 22, 18)
        self.root.setSpacing(12)
        heading = label(title, "h2")
        self.root.addWidget(heading)


class PlaylistEditDialog(_Dialog):
    def __init__(self, title: str = "New playlist", name: str = "", description: str = "",
                 parent: QWidget | None = None, youtube_option: bool = False):
        super().__init__(title, parent)
        self.name = QLineEdit(name)
        self.name.setPlaceholderText("Playlist name")
        self.description = QTextEdit(description)
        self.description.setPlaceholderText("Description (optional)")
        self.description.setFixedHeight(80)
        self.root.addWidget(self.name)
        self.root.addWidget(self.description)
        self.on_youtube = QCheckBox("Create on my YouTube account (private) instead of locally")
        self.on_youtube.setVisible(youtube_option)
        self.root.addWidget(self.on_youtube)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = Button("Cancel", "ghost")
        cancel.clicked.connect(self.reject)
        ok = Button("Save", "primary")
        ok.clicked.connect(self._accept)
        buttons.addWidget(cancel)
        buttons.addWidget(ok)
        self.root.addLayout(buttons)
        self.name.returnPressed.connect(self._accept)

    def _accept(self) -> None:
        if self.name.text().strip():
            self.accept()
        else:
            self.name.setFocus()

    def values(self) -> tuple[str, str]:
        return self.name.text().strip(), self.description.toPlainText().strip()


class SaveToPlaylistDialog(_Dialog):
    """Toggle membership in local playlists; with sign-in, also add to YouTube playlists."""

    def __init__(self, ctx, video: Video, parent: QWidget | None = None):
        super().__init__("Save to playlist", parent, 440)
        self.ctx = ctx
        self.video = video
        self.root.addWidget(label(video.title, "secondary", wrap=True))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setProperty("transparent", True)
        scroll.setMinimumHeight(240)
        body = QWidget()
        self.list = QVBoxLayout(body)
        self.list.setContentsMargins(0, 0, 0, 0)
        self.list.setSpacing(6)
        scroll.setWidget(body)
        self.root.addWidget(scroll, 1)

        self.list.addWidget(section_label("NovaTube · on this PC"))
        self._local_boxes: dict[int, QCheckBox] = {}
        self._fill_local()
        new_btn = Button("New local playlist", "ghost", "plus", size="sm")
        new_btn.clicked.connect(self._new_local)
        self.list.addWidget(new_btn, 0, Qt.AlignmentFlag.AlignLeft)
        self.list.addWidget(Divider())
        self.list.addWidget(section_label("YouTube account"))
        self._yt_holder = QVBoxLayout()
        self.list.addLayout(self._yt_holder)
        self.list.addStretch(1)
        self._load_youtube()

        close = Button("Done", "primary")
        close.clicked.connect(self.accept)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(close)
        self.root.addLayout(row)

    # ------------------------------------------------------------------ local
    def _fill_local(self) -> None:
        containing = self.ctx.library.playlists_containing(self.video.id)
        insert_at = 1
        for pl in self.ctx.library.playlists():
            if pl.id in self._local_boxes:
                continue
            box = QCheckBox(f"{pl.name}  ({pl.item_count})")
            box.setChecked(pl.id in containing)
            box.toggled.connect(lambda checked, pid=pl.id: self._toggle_local(pid, checked))
            self._local_boxes[pl.id] = box
            self.list.insertWidget(insert_at, box)
            insert_at += 1

    def _toggle_local(self, playlist_id: int, checked: bool) -> None:
        if checked:
            self.ctx.library.add_to_playlist(playlist_id, self.video)
        else:
            self.ctx.library.remove_from_playlist(playlist_id, self.video.id)

    def _new_local(self) -> None:
        dlg = PlaylistEditDialog("New local playlist", parent=self)
        if dlg.exec():
            name, desc = dlg.values()
            pid = self.ctx.library.create_playlist(name, desc)
            self.ctx.library.add_to_playlist(pid, self.video)
            for box in self._local_boxes.values():
                box.setParent(None)
            self._local_boxes.clear()
            self._fill_local()

    # ------------------------------------------------------------------ YouTube
    def _load_youtube(self) -> None:
        if not self.ctx.signed_in():
            text = label("Sign in with Google to save to your YouTube playlists.", "muted", wrap=True)
            self._yt_holder.addWidget(text)
            sign_in = Button("Sign in with Google", "outline", "login", size="sm")
            sign_in.clicked.connect(lambda: (self.accept(), self.ctx.require_sign_in("Sign in to use your YouTube playlists.")))
            self._yt_holder.addWidget(sign_in, 0, Qt.AlignmentFlag.AlignLeft)
            return
        spinner = Spinner(24)
        self._yt_holder.addWidget(spinner)

        def done(page) -> None:
            spinner.hide()
            if not page.items:
                self._yt_holder.addWidget(label("You don't have YouTube playlists yet.", "muted"))
            for playlist in page.items:
                self._yt_holder.addWidget(self._yt_row(playlist))
            hint = label("Adding uses 50 units of your daily API quota.", "muted")
            self._yt_holder.addWidget(hint)

        def failed(exc) -> None:
            spinner.hide()
            self._yt_holder.addWidget(label(f"Couldn't load YouTube playlists: {exc}", "error", wrap=True))

        self.ctx.run(self.ctx.youtube.my_playlists, on_done=done, on_error=failed, owner=self)

    def _yt_row(self, playlist: Playlist) -> QWidget:
        button = Button(f"Add to “{playlist.title}”", "ghost", "plus", size="sm")
        button.setToolTip("Adds the video to this playlist on your YouTube account")

        def add() -> None:
            button.setEnabled(False)
            self.ctx.run(self.ctx.youtube.add_to_playlist, playlist.id, self.video.id, owner=self,
                         on_done=lambda _r: (button.setText(f"Added to “{playlist.title}”"),
                                             button.set_icon_name("check"), self.ctx.toast(f"Saved to {playlist.title} on YouTube")),
                         on_error=lambda exc: (button.setEnabled(True), self.ctx.error_toast(exc)))

        button.clicked.connect(add)
        return button
