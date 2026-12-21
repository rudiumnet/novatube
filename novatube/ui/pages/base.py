"""Page base classes: lifecycle hooks, stale-result protection and a scrolling layout."""
from __future__ import annotations

from typing import Any, Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QScrollArea, QVBoxLayout, QWidget

from novatube.services.youtube.errors import AuthRequiredError, NotConfiguredError, friendly_message


class BasePage(QWidget):
    title = ""
    route = ""

    def __init__(self, ctx, parent: QWidget | None = None):
        super().__init__(parent)
        self.ctx = ctx
        self.setObjectName("Page")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self._generation = 0
        self.params: dict[str, Any] = {}

    # lifecycle ---------------------------------------------------------------
    def on_enter(self, params: dict[str, Any]) -> None:
        """Called every time the router shows this page."""
        self.params = params

    def on_leave(self) -> None:
        pass

    def refresh(self) -> None:
        pass

    # background work -----------------------------------------------------------
    def next_generation(self) -> int:
        self._generation += 1
        return self._generation

    def run(self, fn: Callable[..., Any], *args: Any, on_done: Callable[[Any], None],
            on_error: Callable[[BaseException], None] | None = None, generation: int | None = None, **kwargs: Any):
        """Run ``fn`` off the UI thread; drop the result if the page moved on (newer generation)."""
        gen = self._generation if generation is None else generation

        def done(result: Any) -> None:
            if gen == self._generation:
                on_done(result)

        def failed(exc: BaseException) -> None:
            if gen != self._generation:
                return
            if on_error is not None:
                on_error(exc)
            else:
                self.ctx.error_toast(exc)

        return self.ctx.run(fn, *args, on_done=done, on_error=failed, owner=self, **kwargs)

    def error_text(self, exc: BaseException) -> str:
        return friendly_message(exc)

    def show_error_state(self, state, exc: BaseException, retry: Callable[[], None]) -> None:
        if isinstance(exc, NotConfiguredError):
            state.show_empty("key", "Connect NovaTube to YouTube", friendly_message(exc), "Set up API key",
                             lambda: self.ctx.router.navigate("setup"))
        elif isinstance(exc, AuthRequiredError):
            state.show_empty("login", "Sign in required", friendly_message(exc), "Sign in with Google",
                             lambda: self.ctx.require_sign_in(friendly_message(exc)))
        else:
            state.show_error(friendly_message(exc), "Try again", retry)


class ScrollPage(BasePage):
    """A page whose content scrolls vertically, with comfortable margins."""

    def __init__(self, ctx, parent: QWidget | None = None, margins: tuple[int, int, int, int] = (32, 22, 32, 36),
                 spacing: int = 26):
        super().__init__(ctx, parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.body = QWidget()
        self.body.setObjectName("PageBody")
        self.content = QVBoxLayout(self.body)
        self.content.setContentsMargins(*margins)
        self.content.setSpacing(spacing)
        self.scroll.setWidget(self.body)
        outer.addWidget(self.scroll)

    def scroll_to_top(self) -> None:
        self.scroll.verticalScrollBar().setValue(0)

    def near_bottom(self, threshold: int = 600) -> bool:
        bar = self.scroll.verticalScrollBar()
        return bar.maximum() - bar.value() < threshold
