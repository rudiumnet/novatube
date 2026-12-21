"""Bundled typefaces (Barlow family, SIL OFL) with system fallbacks."""
from __future__ import annotations

import logging
import sys

from PySide6.QtGui import QFont, QFontDatabase

from novatube.app import config

log = logging.getLogger(__name__)

UI_FAMILY = "Barlow"
DISPLAY_FAMILY = "Barlow Semi Condensed"
_fallback_ui = "Segoe UI" if sys.platform == "win32" else "Sans Serif"
_fallback_display = "Bahnschrift" if sys.platform == "win32" else _fallback_ui
_loaded = {"ui": False, "display": False}


def load_fonts() -> None:
    folder = config.resource_path("fonts")
    if not folder.exists():
        log.warning("Font folder missing: %s", folder)
        return
    for path in sorted(folder.glob("*.ttf")):
        font_id = QFontDatabase.addApplicationFont(str(path))
        if font_id < 0:
            log.warning("Could not load font %s", path.name)
            continue
        families = QFontDatabase.applicationFontFamilies(font_id)
        if UI_FAMILY in families:
            _loaded["ui"] = True
        if DISPLAY_FAMILY in families:
            _loaded["display"] = True


def ui_family() -> str:
    return UI_FAMILY if _loaded["ui"] else _fallback_ui


def display_family() -> str:
    return DISPLAY_FAMILY if _loaded["display"] else _fallback_display


def ui_font(px: int = 14, weight: QFont.Weight = QFont.Weight.Medium, italic: bool = False) -> QFont:
    font = QFont(ui_family())
    font.setPixelSize(px)
    font.setWeight(weight)
    font.setItalic(italic)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return font


def display_font(px: int = 28, weight: QFont.Weight = QFont.Weight.ExtraBold, italic: bool = True) -> QFont:
    font = QFont(display_family())
    font.setPixelSize(px)
    font.setWeight(weight)
    font.setItalic(italic)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return font
