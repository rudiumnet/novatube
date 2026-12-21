"""In-app navigation: named routes with parameters and back/forward history."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from PySide6.QtCore import QObject, Signal

ROUTES = (
    "setup", "home", "discover", "subscriptions", "playlists", "playlist", "watch_later", "history",
    "liked", "channel", "watch", "search", "settings",
)


@dataclass
class Route:
    name: str
    params: dict[str, Any] = field(default_factory=dict)

    def same_as(self, other: "Route | None") -> bool:
        return other is not None and other.name == self.name and other.params == self.params


class Router(QObject):
    navigated = Signal(object, object)   # (Route new, Route | None previous)
    history_changed = Signal()

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self.current: Route | None = None
        self._back: list[Route] = []
        self._forward: list[Route] = []

    def navigate(self, name: str, **params: Any) -> None:
        if name not in ROUTES:
            raise ValueError(f"Unknown route {name}")
        route = Route(name, params)
        if route.same_as(self.current):
            return
        previous = self.current
        if previous is not None and previous.name != "setup":
            self._back.append(previous)
            del self._back[:-50]
        self._forward.clear()
        self.current = route
        self.navigated.emit(route, previous)
        self.history_changed.emit()

    def replace(self, name: str, **params: Any) -> None:
        previous = self.current
        self.current = Route(name, params)
        self.navigated.emit(self.current, previous)
        self.history_changed.emit()

    def can_go_back(self) -> bool:
        return bool(self._back)

    def can_go_forward(self) -> bool:
        return bool(self._forward)

    def back(self) -> None:
        if not self._back:
            return
        previous = self.current
        if previous is not None:
            self._forward.append(previous)
        self.current = self._back.pop()
        self.navigated.emit(self.current, previous)
        self.history_changed.emit()

    def forward(self) -> None:
        if not self._forward:
            return
        previous = self.current
        if previous is not None:
            self._back.append(previous)
        self.current = self._forward.pop()
        self.navigated.emit(self.current, previous)
        self.history_changed.emit()
