"""Application-wide constants and filesystem locations."""
from __future__ import annotations

import os
import sys
from pathlib import Path

from novatube import __app_name__, __version__

APP_NAME = __app_name__
APP_VERSION = __version__
ORG_NAME = "NovaTube"

# Identity of this API client. YouTube's Required Minimum Functionality asks embedded-player
# clients to send an HTTPS Referer whose domain is the app's ID (reverse-DNS form where it
# applies). The player page is loaded with this base URL, so Chromium sends
# "Referer: https://com.novatube.desktop/" for the embed. If you distribute your own build,
# change this to a reverse-DNS ID you own and keep it stable across versions.
APP_ID = os.environ.get("NOVATUBE_APP_ID", "com.novatube.desktop")
PLAYER_ORIGIN = f"https://{APP_ID}"
PLAYER_BASE_URL = f"{PLAYER_ORIGIN}/player.html"

YOUTUBE_API_BASE = "https://www.googleapis.com/youtube/v3"
GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_REVOKE_URL = "https://oauth2.googleapis.com/revoke"
# A single scope covers reading the account plus rating, subscribing and editing playlists.
OAUTH_SCOPES = ("https://www.googleapis.com/auth/youtube",)
DEFAULT_DAILY_QUOTA = 10_000

YOUTUBE_TOS_URL = "https://www.youtube.com/t/terms"
GOOGLE_PRIVACY_URL = "https://policies.google.com/privacy"
GOOGLE_PERMISSIONS_URL = "https://myaccount.google.com/connections"
CLOUD_CONSOLE_URL = "https://console.cloud.google.com/apis/library/youtube.googleapis.com"
CLOUD_CREDENTIALS_URL = "https://console.cloud.google.com/apis/credentials"

DB_FILENAME = "novatube.db"
USER_AGENT = f"{APP_NAME}/{APP_VERSION} (+desktop; {APP_ID})"


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def resource_root() -> Path:
    """Folder holding bundled resources (fonts, images, player page)."""
    if is_frozen() and hasattr(sys, "_MEIPASS"):
        return Path(getattr(sys, "_MEIPASS")) / "novatube" / "resources"
    return Path(__file__).resolve().parent.parent / "resources"


def resource_path(*parts: str) -> Path:
    return resource_root().joinpath(*parts)


def user_data_dir() -> Path:
    """Per-user writable folder, always outside the executable's directory."""
    override = os.environ.get("NOVATUBE_DATA_DIR")
    if override:
        path = Path(override)
    elif sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        path = Path(base) / APP_NAME
    elif sys.platform == "darwin":
        path = Path.home() / "Library" / "Application Support" / APP_NAME
    else:
        base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
        path = Path(base) / "novatube"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _sub(name: str) -> Path:
    path = user_data_dir() / name
    path.mkdir(parents=True, exist_ok=True)
    return path


def cache_dir() -> Path:
    return _sub("cache")


def image_cache_dir() -> Path:
    path = cache_dir() / "images"
    path.mkdir(parents=True, exist_ok=True)
    return path


def log_dir() -> Path:
    return _sub("logs")


def web_profile_dir() -> Path:
    return _sub("webengine")


def database_path() -> Path:
    return user_data_dir() / DB_FILENAME
