"""NovaTube's own line-icon set (24x24 grid, 2px strokes), rendered from SVG and cached."""
from __future__ import annotations

import math
from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer


def _gear() -> str:
    pts = []
    teeth, outer, inner = 8, 10.2, 7.6
    for i in range(teeth):
        a = math.radians(i * 360 / teeth)
        span = math.radians(360 / teeth)
        for frac, r in ((-0.5, inner), (-0.22, inner), (-0.14, outer), (0.14, outer), (0.22, inner)):
            ang = a + frac * span
            pts.append((12 + r * math.cos(ang), 12 + r * math.sin(ang)))
    d = "M" + " L".join(f"{x:.2f} {y:.2f}" for x, y in pts) + " Z"
    return f'<path d="{d}"/><circle cx="12" cy="12" r="3.1"/>'


FILL = 'fill="currentColor" stroke="none"'

ICONS: dict[str, str] = {
    "home": '<path d="M3 10.6 12 3.2l9 7.4"/><path d="M5.2 9.2V19.6a1.2 1.2 0 0 0 1.2 1.2H10v-6h4v6h3.6a1.2 1.2 0 0 0 1.2-1.2V9.2"/>',
    "subscriptions": f'<rect x="3" y="7.5" width="18" height="13" rx="2.6"/><path d="M6.5 4h11"/><path d="M10.2 11.2v5.6l4.9-2.8z" {FILL}/>',
    "discover": '<circle cx="12" cy="12" r="9"/><path d="m15.8 8.2-2.2 5.4-5.4 2.2 2.2-5.4z"/>',
    "playlists": f'<path d="M3.5 6h11M3.5 11h11M3.5 16h6.5"/><path d="M15.5 13.2v7.2l5.6-3.6z" {FILL}/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5.2l3.4 2.1"/>',
    "history": '<path d="M3.6 12.3A8.5 8.5 0 1 0 6.2 6"/><path d="M3.2 3.8v4.6h4.6"/><path d="M12 7.8v4.6l3.1 1.9"/>',
    "heart": '<path d="M12 20.2s-7.6-4.6-9.2-9.5C1.7 7.3 3.9 4 7.3 4c2 0 3.6 1.1 4.7 2.8C13.1 5.1 14.7 4 16.7 4c3.4 0 5.6 3.3 4.5 6.7-1.6 4.9-9.2 9.5-9.2 9.5z"/>',
    "heart-fill": f'<path d="M12 20.2s-7.6-4.6-9.2-9.5C1.7 7.3 3.9 4 7.3 4c2 0 3.6 1.1 4.7 2.8C13.1 5.1 14.7 4 16.7 4c3.4 0 5.6 3.3 4.5 6.7-1.6 4.9-9.2 9.5-9.2 9.5z" {FILL}/>',
    "settings": _gear(),
    "search": '<circle cx="10.8" cy="10.8" r="6.8"/><path d="m20 20-4.2-4.2"/>',
    "filter": '<path d="M4 6.5h9M17.5 6.5H20M4 12h2.5M11 12h9M4 17.5h8M16.5 17.5H20"/><circle cx="15.2" cy="6.5" r="2.1"/><circle cx="8.7" cy="12" r="2.1"/><circle cx="14.2" cy="17.5" r="2.1"/>',
    "moon": '<path d="M20 14.6A8.2 8.2 0 1 1 9.4 4a6.6 6.6 0 0 0 10.6 10.6z"/>',
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2.6v2.2M12 19.2v2.2M2.6 12h2.2M19.2 12h2.2M5.4 5.4 7 7M17 17l1.6 1.6M5.4 18.6 7 17M17 7l1.6-1.6"/>',
    "bell": '<path d="M6 16.5v-5.3a6 6 0 1 1 12 0v5.3l1.6 1.9H4.4z"/><path d="M9.8 20.6a2.3 2.3 0 0 0 4.4 0"/>',
    "user": '<circle cx="12" cy="8.4" r="3.9"/><path d="M4.4 20.6c1.2-3.7 4.1-5.6 7.6-5.6s6.4 1.9 7.6 5.6"/>',
    "menu": '<path d="M4 6.5h16M4 12h16M4 17.5h16"/>',
    "chevron-left": '<path d="m14.6 5.4-6.6 6.6 6.6 6.6"/>',
    "chevron-right": '<path d="m9.4 5.4 6.6 6.6-6.6 6.6"/>',
    "chevron-down": '<path d="m5.4 9.4 6.6 6.6 6.6-6.6"/>',
    "chevron-up": '<path d="m5.4 14.6 6.6-6.6 6.6 6.6"/>',
    "arrow-left": '<path d="M19.5 12H5M11 5.5 4.5 12l6.5 6.5"/>',
    "arrow-right": '<path d="M4.5 12H19M13 5.5l6.5 6.5-6.5 6.5"/>',
    "play": f'<path d="M7.8 5.3v13.4a1.1 1.1 0 0 0 1.7.9l10.4-6.7a1.1 1.1 0 0 0 0-1.8L9.5 4.4a1.1 1.1 0 0 0-1.7.9z" {FILL}/>',
    "pause": f'<rect x="6.2" y="4.8" width="4.2" height="14.4" rx="1.3" {FILL}/><rect x="13.6" y="4.8" width="4.2" height="14.4" rx="1.3" {FILL}/>',
    "skip-prev": f'<rect x="4.6" y="5" width="2.6" height="14" rx="1.1" {FILL}/><path d="M19.4 6v12a.9.9 0 0 1-1.4.75L9.3 12.75a.9.9 0 0 1 0-1.5L18 5.25A.9.9 0 0 1 19.4 6z" {FILL}/>',
    "skip-next": f'<rect x="16.8" y="5" width="2.6" height="14" rx="1.1" {FILL}/><path d="M4.6 6v12a.9.9 0 0 0 1.4.75l8.7-6a.9.9 0 0 0 0-1.5L6 5.25A.9.9 0 0 0 4.6 6z" {FILL}/>',
    "volume": f'<path d="M3.8 9.6h3.4L11.6 6v12l-4.4-3.6H3.8z" {FILL}/><path d="M15.2 9.2a3.9 3.9 0 0 1 0 5.6M17.9 6.6a7.6 7.6 0 0 1 0 10.8"/>',
    "volume-low": f'<path d="M3.8 9.6h3.4L11.6 6v12l-4.4-3.6H3.8z" {FILL}/><path d="M15.2 9.2a3.9 3.9 0 0 1 0 5.6"/>',
    "volume-mute": f'<path d="M3.8 9.6h3.4L11.6 6v12l-4.4-3.6H3.8z" {FILL}/><path d="m15.5 9.5 5 5M20.5 9.5l-5 5"/>',
    "theater": '<rect x="2.5" y="6.5" width="19" height="11" rx="2"/>',
    "theater-exit": '<rect x="5" y="5" width="14" height="14" rx="2"/><path d="M5 15h14"/>',
    "fullscreen": '<path d="M4 9V5.6A1.6 1.6 0 0 1 5.6 4H9M15 4h3.4A1.6 1.6 0 0 1 20 5.6V9M20 15v3.4a1.6 1.6 0 0 1-1.6 1.6H15M9 20H5.6A1.6 1.6 0 0 1 4 18.4V15"/>',
    "fullscreen-exit": '<path d="M9 4v3.4A1.6 1.6 0 0 1 7.4 9H4M20 9h-3.4A1.6 1.6 0 0 1 15 7.4V4M15 20v-3.4a1.6 1.6 0 0 1 1.6-1.6H20M4 15h3.4A1.6 1.6 0 0 1 9 16.6V20"/>',
    "pip": f'<rect x="2.5" y="4.5" width="19" height="15" rx="2.2"/><rect x="11.6" y="11.4" width="7.4" height="5.6" rx="1.2" {FILL}/>',
    "expand": '<path d="M14 4h6v6M20 4l-7 7M10 20H4v-6M4 20l7-7"/>',
    "cc": '<rect x="2.5" y="5" width="19" height="14" rx="3"/><path d="M10.6 10.1a2.4 2.4 0 1 0 0 3.8M17.2 10.1a2.4 2.4 0 1 0 0 3.8"/>',
    "music": '<path d="M9 18V5.6l11-2.1V16"/><circle cx="6.5" cy="18" r="2.5"/><circle cx="17.5" cy="16" r="2.5"/>',
    "sparkles": '<path d="M11 3.2l1.9 4.9 4.9 1.9-4.9 1.9L11 16.8l-1.9-4.9L4.2 10l4.9-1.9z"/><path d="M18.6 14.6l.8 2.1 2.1.8-2.1.8-.8 2.1-.8-2.1-2.1-.8 2.1-.8z"/>',
    "bars": '<path d="M4 20v-5M8 20V9.5M12 20V4.5M16 20v-8M20 20v-4"/>',
    "thumbs-up": '<path d="M7.2 11v9.2H4.6a1.1 1.1 0 0 1-1.1-1.1v-7a1.1 1.1 0 0 1 1.1-1.1z"/><path d="M7.2 11 11 3.6c1.5 0 2.6 1.2 2.6 2.6v3.4h5.2a2 2 0 0 1 2 2.3l-1.2 6.6a2.1 2.1 0 0 1-2.1 1.7H7.2"/>',
    "thumbs-down": '<g transform="rotate(180 12 12)"><path d="M7.2 11v9.2H4.6a1.1 1.1 0 0 1-1.1-1.1v-7a1.1 1.1 0 0 1 1.1-1.1z"/><path d="M7.2 11 11 3.6c1.5 0 2.6 1.2 2.6 2.6v3.4h5.2a2 2 0 0 1 2 2.3l-1.2 6.6a2.1 2.1 0 0 1-2.1 1.7H7.2"/></g>',
    "thumbs-up-fill": f'<path d="M7.2 11v9.2H4.6a1.1 1.1 0 0 1-1.1-1.1v-7a1.1 1.1 0 0 1 1.1-1.1z" {FILL}/><path d="M7.2 11 11 3.6c1.5 0 2.6 1.2 2.6 2.6v3.4h5.2a2 2 0 0 1 2 2.3l-1.2 6.6a2.1 2.1 0 0 1-2.1 1.7H7.2z" {FILL}/>',
    "thumbs-down-fill": f'<g transform="rotate(180 12 12)"><path d="M7.2 11v9.2H4.6a1.1 1.1 0 0 1-1.1-1.1v-7a1.1 1.1 0 0 1 1.1-1.1z" {FILL}/><path d="M7.2 11 11 3.6c1.5 0 2.6 1.2 2.6 2.6v3.4h5.2a2 2 0 0 1 2 2.3l-1.2 6.6a2.1 2.1 0 0 1-2.1 1.7H7.2z" {FILL}/></g>',
    "share": '<path d="M14 4.6 20.2 11 14 17.4"/><path d="M20 11h-8.6A7.4 7.4 0 0 0 4 18.4v1"/>',
    "save": '<path d="M4 6h12M4 11h12M4 16h7.5"/><path d="M18 13.2v7.4M14.3 16.9h7.4"/>',
    "more": f'<circle cx="12" cy="5.4" r="1.7" {FILL}/><circle cx="12" cy="12" r="1.7" {FILL}/><circle cx="12" cy="18.6" r="1.7" {FILL}/>',
    "more-h": f'<circle cx="5.4" cy="12" r="1.7" {FILL}/><circle cx="12" cy="12" r="1.7" {FILL}/><circle cx="18.6" cy="12" r="1.7" {FILL}/>',
    "queue": f'<path d="M8.5 6h11.5M8.5 12h11.5M8.5 18h11.5"/><circle cx="4.4" cy="6" r="1.2" {FILL}/><circle cx="4.4" cy="12" r="1.2" {FILL}/><circle cx="4.4" cy="18" r="1.2" {FILL}/>',
    "queue-add": '<path d="M4 6h11M4 11h11M4 16h6.5"/><path d="M17.5 12.5v8M13.5 16.5h8"/>',
    "play-next": f'<path d="M4 6h11M4 11h7M4 16h7"/><path d="M14 11.4v8.2l6.4-4.1z" {FILL}/>',
    "grid": '<rect x="3.6" y="3.6" width="7" height="7" rx="1.6"/><rect x="13.4" y="3.6" width="7" height="7" rx="1.6"/><rect x="3.6" y="13.4" width="7" height="7" rx="1.6"/><rect x="13.4" y="13.4" width="7" height="7" rx="1.6"/>',
    "close": '<path d="M6.2 6.2l11.6 11.6M17.8 6.2 6.2 17.8"/>',
    "minimize": '<path d="M5.5 12.5h13"/>',
    "maximize": '<rect x="5.5" y="5.5" width="13" height="13" rx="1.6"/>',
    "restore": '<rect x="5" y="8.2" width="10.8" height="10.8" rx="1.5"/><path d="M8.4 5h9.1A1.5 1.5 0 0 1 19 6.5v9.1"/>',
    "external": '<path d="M14 4h6v6M20 4l-8.6 8.6"/><path d="M18.4 14v4.4a1.6 1.6 0 0 1-1.6 1.6H5.6A1.6 1.6 0 0 1 4 18.4V7.2a1.6 1.6 0 0 1 1.6-1.6H10"/>',
    "check": '<path d="m5 12.6 4.6 4.6L19.2 7.6"/>',
    "check-circle": '<circle cx="12" cy="12" r="9"/><path d="m8 12.3 2.8 2.8L16.2 9.6"/>',
    "gamepad": f'<path d="M7.6 7.2h8.8a5 5 0 0 1 4.9 6l-.8 4a2.4 2.4 0 0 1-4.1 1.2L14 16.1h-4l-2.4 2.3a2.4 2.4 0 0 1-4.1-1.2l-.8-4a5 5 0 0 1 4.9-6z"/><path d="M8.2 10.2v4M6.2 12.2h4"/><circle cx="15.6" cy="11.2" r="1" {FILL}/><circle cx="17.6" cy="13.3" r="1" {FILL}/>',
    "cpu": '<rect x="6" y="6" width="12" height="12" rx="2"/><rect x="9.4" y="9.4" width="5.2" height="5.2" rx="1"/><path d="M9.2 2.6v3.4M14.8 2.6v3.4M9.2 18v3.4M14.8 18v3.4M2.6 9.2H6M2.6 14.8H6M18 9.2h3.4M18 14.8h3.4"/>',
    "film": '<rect x="3" y="9.2" width="18" height="11.2" rx="2"/><path d="M3.4 9.2 4.6 5a1.5 1.5 0 0 1 1.8-1l13.4 3.7.8 1.5"/><path d="m8.6 4.6 1.5 4.4M14 6.1l1.5 3.1"/>',
    "live": f'<circle cx="12" cy="12" r="2.3" {FILL}/><path d="M8.3 8.3a5.3 5.3 0 0 0 0 7.4M15.7 8.3a5.3 5.3 0 0 1 0 7.4M5.4 5.4a9.4 9.4 0 0 0 0 13.2M18.6 5.4a9.4 9.4 0 0 1 0 13.2"/>',
    "code": '<path d="m8 7-5 5 5 5M16 7l5 5-5 5M13.6 4.4l-3.2 15.2"/>',
    "trash": '<path d="M4 7h16M10 11v6M14 11v6M6 7l1 12a2 2 0 0 0 2 1.9h6A2 2 0 0 0 17 19l1-12M9 7V4.5h6V7"/>',
    "refresh": '<path d="M20 12a8 8 0 1 1-2.4-5.7"/><path d="M20 4v4.6h-4.6"/>',
    "info": f'<circle cx="12" cy="12" r="9"/><path d="M12 11v5.6"/><circle cx="12" cy="7.8" r="1.1" {FILL}/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "minus": '<path d="M5 12h14"/>',
    "logout": '<path d="M14 4h4.4A1.6 1.6 0 0 1 20 5.6v12.8a1.6 1.6 0 0 1-1.6 1.6H14"/><path d="M10 16.2 5.8 12 10 7.8M5.8 12H16"/>',
    "login": '<path d="M14 4h4.4A1.6 1.6 0 0 1 20 5.6v12.8a1.6 1.6 0 0 1-1.6 1.6H14"/><path d="M9.6 7.8 13.8 12l-4.2 4.2M13.8 12H3.8"/>',
    "key": '<circle cx="8" cy="15.2" r="4.2"/><path d="m11 12.2 8.6-8.6M16 7.4l2.6 2.6M13.8 9.6l2 2"/>',
    "folder": '<path d="M3.5 7.5A1.5 1.5 0 0 1 5 6h4.2l2 2.1H19a1.5 1.5 0 0 1 1.5 1.5v8A1.5 1.5 0 0 1 19 19H5a1.5 1.5 0 0 1-1.5-1.5z"/>',
    "keyboard": '<rect x="2.5" y="6" width="19" height="12" rx="2.2"/><path d="M6.2 9.8h.01M9.6 9.8h.01M13 9.8h.01M16.4 9.8h.01M7.6 14.2h8.8"/>',
    "palette": f'<path d="M12 3a9 9 0 1 0 0 18c1.1 0 1.8-.8 1.8-1.8 0-.5-.2-.9-.5-1.2a1.8 1.8 0 0 1 1.3-3H16a5 5 0 0 0 5-5C21 6.5 17 3 12 3z"/><circle cx="7.6" cy="11.2" r="1.2" {FILL}/><circle cx="10.4" cy="7.4" r="1.2" {FILL}/><circle cx="15.2" cy="7.6" r="1.2" {FILL}/>',
    "layout": '<rect x="3" y="4" width="18" height="16" rx="2.2"/><path d="M9 4v16M9 10h12"/>',
    "database": '<ellipse cx="12" cy="6" rx="8" ry="3"/><path d="M4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>',
    "link": '<path d="M10.2 13.8a4.4 4.4 0 0 0 6.2 0l3-3a4.4 4.4 0 0 0-6.2-6.2l-1.1 1.1"/><path d="M13.8 10.2a4.4 4.4 0 0 0-6.2 0l-3 3a4.4 4.4 0 0 0 6.2 6.2l1.1-1.1"/>',
    "crown": '<path d="m3.6 8.2 4.2 3.6L12 5.2l4.2 6.6 4.2-3.6-1.8 10H5.4z"/><path d="M5.6 20.6h12.8"/>',
    "shuffle": '<path d="M3 7h3.4c2 0 3.2.9 4.2 2.6l2.6 4.8c1 1.7 2.2 2.6 4.2 2.6H21M3 17h3.4c1.3 0 2.2-.4 3-1.2M14.4 8.2c.8-.8 1.7-1.2 3-1.2H21"/><path d="M18.6 4.4 21 7l-2.4 2.6M18.6 14.4 21 17l-2.4 2.6"/>',
    "repeat": '<path d="M4 11V9.6A3.6 3.6 0 0 1 7.6 6H19.6M16.6 3l3 3-3 3M20 13v1.4a3.6 3.6 0 0 1-3.6 3.6H4.4M7.4 21l-3-3 3-3"/>',
    "speed": f'<path d="M4.4 17.2a8.6 8.6 0 1 1 15.2 0"/><path d="m12 13.2 4.2-4.6"/><circle cx="12" cy="13.2" r="1.5" {FILL}/>',
    "drag": f'<circle cx="9" cy="6" r="1.4" {FILL}/><circle cx="15" cy="6" r="1.4" {FILL}/><circle cx="9" cy="12" r="1.4" {FILL}/><circle cx="15" cy="12" r="1.4" {FILL}/><circle cx="9" cy="18" r="1.4" {FILL}/><circle cx="15" cy="18" r="1.4" {FILL}/>',
    "eye-off": '<path d="M3.5 3.5l17 17"/><path d="M10.5 6.1A9.6 9.6 0 0 1 12 6c5 0 8.5 4.6 9.4 6-.4.7-1.3 1.9-2.6 3.1M6.6 7.7C4.7 9 3.3 10.7 2.6 12c.9 1.4 4.4 6 9.4 6 1.6 0 3-.4 4.2-1.1"/><path d="M9.9 9.9a3 3 0 0 0 4.2 4.2"/>',
    "block": '<circle cx="12" cy="12" r="9"/><path d="m5.7 5.7 12.6 12.6"/>',
    "copy": '<rect x="8.2" y="8.2" width="12" height="12" rx="2"/><path d="M15.8 8.2V5.6A1.6 1.6 0 0 0 14.2 4H5.6A1.6 1.6 0 0 0 4 5.6v8.6a1.6 1.6 0 0 0 1.6 1.6h2.6"/>',
    "hash": '<path d="M5 9h15M4 15h15M10.2 3.6 8 20.4M16.2 3.6 14 20.4"/>',
    "globe": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.5 2.7 3.8 5.7 3.8 9s-1.3 6.3-3.8 9c-2.5-2.7-3.8-5.7-3.8-9S9.5 5.7 12 3z"/>',
    "wifi-off": '<path d="M3.5 3.5l17 17"/><path d="M8.6 8.9A15 15 0 0 0 2.2 12.4M21.8 12.4a15 15 0 0 0-6.9-3.9M5.6 15.6A10 10 0 0 1 10 13.1M18.4 15.6a10 10 0 0 0-2.7-1.8M9.2 18.8a4.6 4.6 0 0 1 5.6 0"/>',
    "alert": f'<path d="M12 3.6 21.5 20H2.5z"/><path d="M12 9.6v4.6"/><circle cx="12" cy="17.1" r="1.1" {FILL}/>',
    "shield": '<path d="M12 3 4.6 6v5.6c0 4.6 3.1 8.3 7.4 9.4 4.3-1.1 7.4-4.8 7.4-9.4V6z"/><path d="m8.8 12 2.3 2.3 4.2-4.4"/>',
    "calendar": '<rect x="3.5" y="5" width="17" height="15.5" rx="2.2"/><path d="M3.5 9.8h17M8 3v4M16 3v4"/>',
    "eye": '<path d="M2.6 12C3.5 10.6 7 6 12 6s8.5 4.6 9.4 6c-.9 1.4-4.4 6-9.4 6s-8.5-4.6-9.4-6z"/><circle cx="12" cy="12" r="3"/>',
    "sort": '<path d="M7 4v16M3.6 16.6 7 20l3.4-3.4M17 20V4M13.6 7.4 17 4l3.4 3.4"/>',
    "edit": '<path d="M4 20h4.2L19.4 8.8a2.3 2.3 0 0 0-3.2-3.2L5 16.8z"/><path d="m14.6 7.2 3.2 3.2"/>',
    "download": '<path d="M12 4v11M7.4 10.6 12 15.2l4.6-4.6M4.5 19.5h15"/>',
    "upload": '<path d="M12 15V4M7.4 8.4 12 3.8l4.6 4.6M4.5 19.5h15"/>',
    "comment": '<path d="M4 5.6A1.6 1.6 0 0 1 5.6 4h12.8A1.6 1.6 0 0 1 20 5.6v9.8a1.6 1.6 0 0 1-1.6 1.6H9.4L5 20.4V17H5.6A1.6 1.6 0 0 1 4 15.4z"/>',
    "sliders-v": '<path d="M6 4v5M6 13v7M12 4v9M12 17v3M18 4v2M18 10v10"/><circle cx="6" cy="11" r="2"/><circle cx="12" cy="15" r="2"/><circle cx="18" cy="8" r="2"/>',
}

LOGO_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
<stop offset="0" stop-color="#FF6168"/><stop offset="0.5" stop-color="#FF202B"/><stop offset="1" stop-color="#C20D17"/>
</linearGradient></defs>
<path d="M5 45.5C10.5 32 20 21.5 33.5 13.5" fill="none" stroke="#FF202B" stroke-width="3.4" stroke-linecap="round" opacity="0.55"/>
<path d="M3.5 54C8.5 46 13.5 40.5 19.5 36" fill="none" stroke="#FF202B" stroke-width="2.6" stroke-linecap="round" opacity="0.35"/>
<path d="M21 15.6C21 12.1 24.8 9.9 27.8 11.8L53.4 27.9C56.3 29.7 56.3 34 53.4 35.8L27.8 51.9C24.8 53.8 21 51.6 21 48.1Z"
 fill="none" stroke="url(#g)" stroke-width="6.2" stroke-linejoin="round"/>
<path d="M34.6 24.6l2.1 5 5 2.1-5 2.1-2.1 5-2.1-5-5-2.1 5-2.1z" fill="url(#g)"/>
</svg>"""


def svg_markup(name: str, color: str, stroke_width: float = 2.0) -> str:
    body = ICONS.get(name) or ICONS["info"]
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
        f'stroke="{color}" stroke-width="{stroke_width}" stroke-linecap="round" stroke-linejoin="round" '
        f'color="{color}">{body.replace("currentColor", color)}</svg>'
    )


@lru_cache(maxsize=2048)
def _render(markup: str, size: int, dpr: float) -> QPixmap:
    px = max(1, int(round(size * dpr)))
    pixmap = QPixmap(px, px)
    pixmap.fill(Qt.GlobalColor.transparent)
    renderer = QSvgRenderer(QByteArray(markup.encode("utf-8")))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter, QRectF(0, 0, px, px))
    painter.end()
    pixmap.setDevicePixelRatio(dpr)
    return pixmap


def _color_name(color: str | QColor) -> str:
    if isinstance(color, QColor):
        return color.name(QColor.NameFormat.HexArgb) if color.alpha() < 255 else color.name()
    return color


def pixmap(name: str, color: str | QColor, size: int = 20, dpr: float = 2.0, stroke: float = 2.0) -> QPixmap:
    return _render(svg_markup(name, _color_name(color), stroke), size, dpr)


def icon(name: str, color: str | QColor, size: int = 20, active_color: str | QColor | None = None,
         stroke: float = 2.0) -> QIcon:
    ico = QIcon()
    for dpr in (1.0, 2.0):
        ico.addPixmap(pixmap(name, color, size, dpr, stroke), QIcon.Mode.Normal, QIcon.State.Off)
        if active_color is not None:
            ico.addPixmap(pixmap(name, active_color, size, dpr, stroke), QIcon.Mode.Normal, QIcon.State.On)
            ico.addPixmap(pixmap(name, active_color, size, dpr, stroke), QIcon.Mode.Active, QIcon.State.On)
    return ico


def logo_pixmap(size: int, dpr: float = 2.0) -> QPixmap:
    return _render(LOGO_SVG, size, dpr)


def app_icon() -> QIcon:
    ico = QIcon()
    for s in (16, 24, 32, 48, 64, 128, 256):
        pm = QPixmap(s, s)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#101114"))
        p.drawRoundedRect(QRectF(0, 0, s, s), s * 0.22, s * 0.22)
        inner = _render(LOGO_SVG, int(s * 0.86), 1.0)
        p.drawPixmap(int(s * 0.07), int(s * 0.07), inner)
        p.end()
        ico.addPixmap(pm)
    return ico


def clear_cache() -> None:
    _render.cache_clear()


ICON_SIZE = QSize(20, 20)
