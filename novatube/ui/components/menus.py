"""Context menus for videos and channels.

Menu items are grouped by where the action happens: NovaTube actions stay on this computer;
YouTube actions use the signed-in Google account.
"""
from __future__ import annotations

from typing import Callable

from PySide6.QtGui import QAction, QFont
from PySide6.QtWidgets import QMenu, QWidget

from novatube.services.youtube.models import Video
from novatube.ui.themes.theme_manager import theme


def _icon(name: str):
    return theme().icon(name, "text_secondary", 18)


def add_header(menu: QMenu, text: str) -> None:
    action = QAction(text.upper(), menu)
    action.setEnabled(False)
    font = QFont(menu.font())
    font.setPixelSize(11)
    font.setBold(True)
    font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.0)
    action.setFont(font)
    menu.addAction(action)


def add_action(menu: QMenu, text: str, icon: str, callback: Callable[[], None], enabled: bool = True) -> QAction:
    action = menu.addAction(_icon(icon), text)
    action.triggered.connect(callback)
    action.setEnabled(enabled)
    return action


def video_menu(ctx, video: Video, parent: QWidget, position: float | None = None,
               extra: list[tuple[str, str, Callable[[], None]]] | None = None) -> QMenu:
    menu = QMenu(parent)
    add_header(menu, "NovaTube · on this PC")
    add_action(menu, "Play next", "play-next", lambda: _play_next(ctx, video))
    add_action(menu, "Add to queue", "queue-add", lambda: _add_queue(ctx, video))
    in_wl = ctx.library.in_watch_later(video.id)
    add_action(menu, "Remove from Watch Later" if in_wl else "Save to Watch Later", "clock",
               lambda: _toggle_wl(ctx, video))
    add_action(menu, "Save to playlist…", "save", lambda: _save_dialog(ctx, video, parent))
    for text, icon, callback in extra or []:
        add_action(menu, text, icon, callback)
    menu.addSeparator()
    share = menu.addMenu(_icon("share"), "Share")
    add_action(share, "Copy video link", "link", lambda: ctx.copy(video.url, "Link copied"))
    if position and position > 1:
        t = int(position)
        add_action(share, "Copy link at current time", "clock",
                   lambda: ctx.copy(f"https://youtu.be/{video.id}?t={t}", "Link with timestamp copied"))
    add_action(menu, "Open on YouTube", "external", lambda: ctx.open_external(video.url))
    menu.addSeparator()
    add_header(menu, "Recommendations")
    add_action(menu, "Not interested", "eye-off", lambda: _hide_video(ctx, video))
    if video.channel_id:
        add_action(menu, f"Don't recommend {video.channel_title or 'this channel'}", "block",
                   lambda: _hide_channel(ctx, video))
    return menu


def _play_next(ctx, video: Video) -> None:
    ctx.queue.play_next(video)
    ctx.toast("Playing next")


def _add_queue(ctx, video: Video) -> None:
    if ctx.queue.add(video):
        ctx.toast(f"Added to queue · {len(ctx.queue)} videos")
    else:
        ctx.toast("Already in your queue")


def _toggle_wl(ctx, video: Video) -> None:
    added = ctx.library.toggle_watch_later(video)
    ctx.toast("Saved to Watch Later" if added else "Removed from Watch Later",
              action_text="Undo", action=lambda: ctx.library.toggle_watch_later(video))


def _save_dialog(ctx, video: Video, parent: QWidget) -> None:
    from novatube.ui.dialogs.playlist_dialogs import SaveToPlaylistDialog

    SaveToPlaylistDialog(ctx, video, parent.window()).exec()


def _hide_video(ctx, video: Video) -> None:
    ctx.library.hide_video(video)
    ctx.recommendations.invalidate()
    ctx.toast("Video hidden from recommendations", action_text="Undo",
              action=lambda: ctx.library.unhide("video", video.id))


def _hide_channel(ctx, video: Video) -> None:
    ctx.library.hide_channel(video.channel_id, video.channel_title)
    ctx.recommendations.invalidate()
    ctx.toast(f"We won't recommend {video.channel_title or 'this channel'} anymore", action_text="Undo",
              action=lambda: ctx.library.unhide("channel", video.channel_id))
