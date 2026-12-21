"""Frameless window support: resize grips, native move/resize, and Windows shadow/rounded corners."""
from __future__ import annotations

import logging
import sys

from PySide6.QtCore import QRect, Qt
from PySide6.QtWidgets import QWidget

log = logging.getLogger(__name__)

GRIP = 6
CORNER = 14


class EdgeGrip(QWidget):
    """Invisible strip along a window edge that starts a native (snap-aware) resize."""

    def __init__(self, window: QWidget, edges: Qt.Edge, cursor: Qt.CursorShape):
        super().__init__(window)
        self.edges = edges
        self.setCursor(cursor)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            handle = self.window().windowHandle()
            if handle is not None:
                handle.startSystemResize(self.edges)
            event.accept()


class FramelessGrips:
    def __init__(self, window: QWidget):
        self.window = window
        E = Qt.Edge
        C = Qt.CursorShape
        self.grips = {
            "top": EdgeGrip(window, E.TopEdge, C.SizeVerCursor),
            "bottom": EdgeGrip(window, E.BottomEdge, C.SizeVerCursor),
            "left": EdgeGrip(window, E.LeftEdge, C.SizeHorCursor),
            "right": EdgeGrip(window, E.RightEdge, C.SizeHorCursor),
            "tl": EdgeGrip(window, E.TopEdge | E.LeftEdge, C.SizeFDiagCursor),
            "tr": EdgeGrip(window, E.TopEdge | E.RightEdge, C.SizeBDiagCursor),
            "bl": EdgeGrip(window, E.BottomEdge | E.LeftEdge, C.SizeBDiagCursor),
            "br": EdgeGrip(window, E.BottomEdge | E.RightEdge, C.SizeFDiagCursor),
        }

    def update(self) -> None:
        w, h = self.window.width(), self.window.height()
        visible = not (self.window.isMaximized() or self.window.isFullScreen())
        geo = {
            "top": QRect(CORNER, 0, w - 2 * CORNER, GRIP),
            "bottom": QRect(CORNER, h - GRIP, w - 2 * CORNER, GRIP),
            "left": QRect(0, CORNER, GRIP, h - 2 * CORNER),
            "right": QRect(w - GRIP, CORNER, GRIP, h - 2 * CORNER),
            "tl": QRect(0, 0, CORNER, CORNER),
            "tr": QRect(w - CORNER, 0, CORNER, CORNER),
            "bl": QRect(0, h - CORNER, CORNER, CORNER),
            "br": QRect(w - CORNER, h - CORNER, CORNER, CORNER),
        }
        for name, grip in self.grips.items():
            grip.setGeometry(geo[name])
            grip.setVisible(visible)
            grip.raise_()


def apply_native_effects(window: QWidget) -> None:
    """On Windows: DWM drop shadow for the frameless window and rounded corners on Windows 11."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        from ctypes import wintypes

        hwnd = wintypes.HWND(int(window.winId()))
        dwm = ctypes.windll.dwmapi

        class MARGINS(ctypes.Structure):
            _fields_ = [("cxLeftWidth", ctypes.c_int), ("cxRightWidth", ctypes.c_int),
                        ("cyTopHeight", ctypes.c_int), ("cyBottomHeight", ctypes.c_int)]

        policy = ctypes.c_int(2)  # DWMNCRP_ENABLED
        dwm.DwmSetWindowAttribute(hwnd, 2, ctypes.byref(policy), ctypes.sizeof(policy))  # DWMWA_NCRENDERING_POLICY
        margins = MARGINS(1, 1, 1, 1)
        dwm.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(margins))
        corner = ctypes.c_int(2)  # DWMWCP_ROUND
        dwm.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(corner), ctypes.sizeof(corner))  # DWMWA_WINDOW_CORNER_PREFERENCE
    except Exception as exc:  # cosmetic only
        log.debug("DWM effects unavailable: %s", exc)


def set_app_user_model_id(app_id: str) -> None:
    """Group taskbar buttons under NovaTube's own icon instead of python.exe's."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
    except Exception:
        pass
