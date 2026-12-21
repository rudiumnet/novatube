"""Subscribe / Follow button.

Signed in: subscribes on YouTube (subscriptions.insert/delete, 50 quota units each).
Signed out: follows the channel locally - NovaTube tracks its uploads through the public
RSS feed and nothing is sent to YouTube.
"""
from __future__ import annotations

from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QMenu, QWidget

from novatube.services.youtube.models import Channel
from novatube.ui.components.common import Button
from novatube.ui.components.menus import add_action


class SubscribeButton(Button):
    def __init__(self, ctx, channel: Channel, parent: QWidget | None = None):
        super().__init__("", "primary", None, parent=parent)
        self.ctx = ctx
        self.channel = channel
        self._subscribed: bool | None = None
        self._busy = False
        self.setMinimumWidth(128)
        self.clicked.connect(self._clicked)
        ctx.account.state_changed.connect(self.refresh)
        ctx.library.follows_changed.connect(self.refresh)
        self.refresh()

    def set_channel(self, channel: Channel) -> None:
        self.channel = channel
        self.refresh()

    @property
    def youtube_mode(self) -> bool:
        return self.ctx.signed_in()

    def refresh(self) -> None:
        if not self.channel.id:
            self.hide()
            return
        self.show()
        if not self.youtube_mode:
            self._apply(self.ctx.library.is_following(self.channel.id))
            return
        self._apply(None)
        self.ctx.run(self.ctx.youtube.subscription_id, self.channel.id, owner=self,
                     on_done=lambda sid: self._apply(bool(sid)),
                     on_error=lambda exc: self._apply(False))

    def _apply(self, subscribed: bool | None) -> None:
        self._subscribed = subscribed
        if self.youtube_mode:
            self.setToolTip("Uses your YouTube account (subscriptions on youtube.com)")
            if subscribed is None:
                self.setText("Subscribe")
                self.set_variant("outline")
                self.set_icon_name("bell")
                self.setEnabled(False)
                return
            self.setEnabled(True)
            self.setText("Subscribed" if subscribed else "Subscribe")
            self.set_variant("outline" if subscribed else "primary")
            self.set_icon_name("bell" if subscribed else None)
        else:
            self.setEnabled(True)
            self.setToolTip("Local follow — stored only in NovaTube and fed from the channel's public uploads feed.\n"
                            "Sign in with Google to subscribe on YouTube instead.")
            self.setText("Following" if subscribed else "Follow")
            self.set_variant("outline" if subscribed else "primary")
            self.set_icon_name("check" if subscribed else "plus")

    def _clicked(self) -> None:
        if self._busy or self._subscribed is None:
            return
        if self._subscribed:
            menu = QMenu(self)
            text = "Unsubscribe on YouTube" if self.youtube_mode else "Unfollow (local)"
            add_action(menu, text, "close", self._unsubscribe)
            menu.exec(self.mapToGlobal(QPoint(0, self.height() + 4)))
            return
        if not self.youtube_mode:
            self.ctx.library.follow(self.channel)
            self.ctx.recommendations.invalidate()
            self.ctx.toast(f"Following {self.channel.title} in NovaTube")
            return
        self._busy = True
        self.setEnabled(False)

        def done(_sub_id) -> None:
            self._busy = False
            self.ctx.recommendations.invalidate()
            self.ctx.toast(f"Subscribed to {self.channel.title}")
            self._apply(True)

        def failed(exc) -> None:
            self._busy = False
            self.ctx.error_toast(exc, "Couldn't subscribe: ")
            self._apply(False)

        self.ctx.run(self.ctx.youtube.subscribe, self.channel.id, on_done=done, on_error=failed, owner=self)

    def _unsubscribe(self) -> None:
        if not self.youtube_mode:
            self.ctx.library.unfollow(self.channel.id)
            self.ctx.recommendations.invalidate()
            self.ctx.toast(f"Unfollowed {self.channel.title}")
            return
        self._busy = True
        self.setEnabled(False)

        def done(_r) -> None:
            self._busy = False
            self.ctx.recommendations.invalidate()
            self.ctx.toast(f"Unsubscribed from {self.channel.title}")
            self._apply(False)

        def failed(exc) -> None:
            self._busy = False
            self.ctx.error_toast(exc, "Couldn't unsubscribe: ")
            self._apply(True)

        self.ctx.run(self.ctx.youtube.unsubscribe, self.channel.id, on_done=done, on_error=failed, owner=self)


class JoinButton(Button):
    """Channel memberships can't be bought through the API; this opens the membership page on YouTube."""

    def __init__(self, ctx, channel: Channel, parent: QWidget | None = None):
        super().__init__("Join", "outline-accent", "crown", parent=parent)
        self.ctx = ctx
        self.channel = channel
        self.setToolTip("Opens this channel's membership page on youtube.com.\n"
                        "Memberships can't be purchased through YouTube's API.")
        self.clicked.connect(self._open)

    def set_channel(self, channel: Channel) -> None:
        self.channel = channel

    def _open(self) -> None:
        if self.channel.id:
            self.ctx.open_external(f"https://www.youtube.com/channel/{self.channel.id}/join")
