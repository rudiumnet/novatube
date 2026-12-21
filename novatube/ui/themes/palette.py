"""Color tokens for NovaTube's dark and light themes."""
from __future__ import annotations

from dataclasses import dataclass, fields

ACCENT = "#FF202B"


@dataclass(frozen=True)
class Palette:
    name: str
    dark: bool
    bg: str
    bg_deep: str
    surface: str
    card: str
    card_hover: str
    elevated: str
    border: str
    border_strong: str
    text: str
    text_secondary: str
    text_muted: str
    accent: str
    accent_hover: str
    accent_pressed: str
    accent_fg: str          # accent used as a text/icon color on the background
    on_accent: str          # text on accent fills
    success: str
    warning: str
    danger: str
    badge_bg: str           # duration badges on thumbnails
    input_bg: str
    scrollbar: str
    wordmark: str           # "Nova" half of the wordmark
    placeholder_a: str      # thumbnail placeholder gradient
    placeholder_b: str

    def as_dict(self) -> dict[str, str]:
        return {f.name: getattr(self, f.name) for f in fields(self) if isinstance(getattr(self, f.name), str)}


DARK = Palette(
    name="dark", dark=True,
    bg="#101114", bg_deep="#0C0D10", surface="#191B20", card="#202229", card_hover="#2A2D36",
    elevated="#1C1E24", border="#2A2D35", border_strong="#3A3E49",
    text="#FFFFFF", text_secondary="#A5A7AF", text_muted="#6E717B",
    accent=ACCENT, accent_hover="#FF3E48", accent_pressed="#D8111C", accent_fg="#FF3B45", on_accent="#FFFFFF",
    success="#2BD47D", warning="#FFB547", danger="#FF4D55",
    badge_bg="#D9000000", input_bg="#15171B", scrollbar="#363943", wordmark="#FFFFFF",
    placeholder_a="#22242B", placeholder_b="#181A1F",
)

LIGHT = Palette(
    name="light", dark=False,
    bg="#F4F5F7", bg_deep="#FFFFFF", surface="#FFFFFF", card="#FFFFFF", card_hover="#EEF0F3",
    elevated="#FFFFFF", border="#E1E3E8", border_strong="#CBCED6",
    text="#101114", text_secondary="#5A5D66", text_muted="#8D9099",
    accent=ACCENT, accent_hover="#FF3E48", accent_pressed="#D8111C", accent_fg="#E0121D", on_accent="#FFFFFF",
    success="#13A15B", warning="#B86E00", danger="#E0121D",
    badge_bg="#C8000000", input_bg="#FFFFFF", scrollbar="#C6C9D0", wordmark="#101114",
    placeholder_a="#E7E9ED", placeholder_b="#DADDE3",
)

# Multipliers applied to accent glows/tints by the "accent intensity" setting.
INTENSITY = {"subtle": 0.55, "balanced": 1.0, "vivid": 1.6}
