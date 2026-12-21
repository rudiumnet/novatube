"""Online/offline detection using the OS network-information backend when available."""
from __future__ import annotations

import logging

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QNetworkInformation

log = logging.getLogger(__name__)


class NetworkMonitor(QObject):
    online_changed = Signal(bool)

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._info: QNetworkInformation | None = None
        self._online = True
        try:
            if QNetworkInformation.loadDefaultBackend():
                self._info = QNetworkInformation.instance()
        except Exception as exc:  # backend availability depends on the platform
            log.info("Network information backend unavailable: %s", exc)
        if self._info is not None:
            self._online = self._reachable(self._info.reachability())
            self._info.reachabilityChanged.connect(self._on_change)

    @staticmethod
    def _reachable(reachability) -> bool:
        return reachability in (QNetworkInformation.Reachability.Online, QNetworkInformation.Reachability.Unknown,
                                QNetworkInformation.Reachability.Site)

    @property
    def online(self) -> bool:
        return self._online

    def _on_change(self, reachability) -> None:
        online = self._reachable(reachability)
        if online != self._online:
            self._online = online
            self.online_changed.emit(online)

    def report_failure(self) -> None:
        """Called when requests fail at network level and no OS backend is available."""
        if self._info is None and self._online:
            self._online = False
            self.online_changed.emit(False)

    def report_success(self) -> None:
        if self._info is None and not self._online:
            self._online = True
            self.online_changed.emit(True)
