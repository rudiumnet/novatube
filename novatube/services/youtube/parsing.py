"""Pure helpers: durations, counts, dates, chapters, links and description formatting."""
from __future__ import annotations

import html
import re
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING
from urllib.parse import parse_qs, urlparse

if TYPE_CHECKING:
    from novatube.services.youtube.models import Chapter

_ISO_DURATION = re.compile(
    r"^P(?:(?P<w>\d+)W)?(?:(?P<d>\d+)D)?(?:T(?:(?P<h>\d+)H)?(?:(?P<m>\d+)M)?(?:(?P<s>\d+(?:\.\d+)?)S)?)?$"
)
_TIMESTAMP = re.compile(r"(?<![\w:])(?:(\d{1,2}):)?(\d{1,2}):(\d{2})(?![\w:])")
_URL = re.compile(r"(https?://[^\s<>\"')\]]+)", re.IGNORECASE)
_HASHTAG = re.compile(r"(?<![\w&#/])#([^\W_][\w]{0,99})", re.UNICODE)
_VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")


def unescape(text: str) -> str:
    """search.list returns HTML-escaped titles (e.g. &#39;)."""
    return html.unescape(text or "")


# ---------------------------------------------------------------- durations
def parse_iso_duration(value: str | None) -> int | None:
    if not value:
        return None
    match = _ISO_DURATION.match(value.strip())
    if not match:
        return None
    parts = {k: float(v) if v else 0.0 for k, v in match.groupdict().items()}
    total = parts["w"] * 604800 + parts["d"] * 86400 + parts["h"] * 3600 + parts["m"] * 60 + parts["s"]
    return int(total)


def format_duration(seconds: float | int | None) -> str:
    if seconds is None or seconds < 0:
        return ""
    seconds = int(seconds)
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def parse_timestamp(text: str) -> int | None:
    """'1:02:03' or '4:27' -> seconds."""
    parts = text.strip().split(":")
    if not 2 <= len(parts) <= 3 or not all(p.isdigit() for p in parts):
        return None
    nums = [int(p) for p in parts]
    if len(nums) == 2:
        m, s = nums
        h = 0
    else:
        h, m, s = nums
    if s >= 60 or (len(nums) == 3 and m >= 60):
        return None
    return h * 3600 + m * 60 + s


# ---------------------------------------------------------------- numbers
def format_count(n: int | None) -> str:
    if n is None:
        return ""
    if n < 1000:
        return str(n)
    for div, suffix in ((1_000_000_000, "B"), (1_000_000, "M"), (1_000, "K")):
        if n >= div:
            value = n / div
            if value < 10:
                text = f"{value:.1f}".rstrip("0").rstrip(".")
            else:
                text = str(int(value))
            return f"{text}{suffix}"
    return str(n)


def format_views(n: int | None, live: bool = False) -> str:
    if n is None:
        return ""
    word = "watching" if live else ("view" if n == 1 else "views")
    return f"{format_count(n)} {word}"


def format_subscribers(n: int | None) -> str:
    if n is None:
        return ""
    return f"{format_count(n)} subscriber{'s' if n != 1 else ''}"


# ---------------------------------------------------------------- dates
def parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    text = value.strip().replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def timestamp(value: str | None) -> float:
    dt = parse_datetime(value)
    return dt.timestamp() if dt else 0.0


def relative_time(value: str | None, now: datetime | None = None) -> str:
    dt = parse_datetime(value)
    if dt is None:
        return ""
    now = now or datetime.now(timezone.utc)
    seconds = (now - dt).total_seconds()
    if seconds < 0:
        future = -seconds
        if future < 3600:
            return f"in {max(1, int(future // 60))} min"
        if future < 86400:
            return f"in {int(future // 3600)} h"
        return f"on {format_date(value)}"
    for limit, div, unit in (
        (60, 1, None), (3600, 60, "minute"), (86400, 3600, "hour"), (7 * 86400, 86400, "day"),
        (30 * 86400, 7 * 86400, "week"), (365 * 86400, 30 * 86400, "month"), (float("inf"), 365 * 86400, "year"),
    ):
        if seconds < limit:
            if unit is None:
                return "just now"
            n = max(1, int(seconds // div))
            return f"{n} {unit}{'s' if n != 1 else ''} ago"
    return ""


def format_date(value: str | None) -> str:
    dt = parse_datetime(value)
    if not dt:
        return ""
    return f"{dt.strftime('%b')} {dt.day}, {dt.year}"


def rfc3339_days_ago(days: float) -> str:
    dt = datetime.now(timezone.utc) - timedelta(days=days)
    return dt.replace(microsecond=0).isoformat().replace("+00:00", "Z")


# ---------------------------------------------------------------- chapters
def parse_chapters(description: str, duration: int | None = None) -> list["Chapter"]:
    """Chapters as YouTube derives them from descriptions.

    Rules mirrored from YouTube: the list starts at 0:00, has at least three entries in
    ascending order, and each chapter lasts at least 10 seconds.
    """
    from novatube.services.youtube.models import Chapter

    found: list[tuple[int, str]] = []
    for line in (description or "").splitlines():
        match = _TIMESTAMP.search(line)
        if not match:
            continue
        seconds = parse_timestamp(match.group(0))
        if seconds is None:
            continue
        title = (line[: match.start()] + " " + line[match.end():]).strip()
        title = re.sub(r"^[\s\-–—:|•·.)\]]+|[\s\-–—:|•·(\[]+$", "", title).strip()
        found.append((seconds, title or format_duration(seconds)))
    if len(found) < 3 or found[0][0] != 0:
        return []
    chapters: list[Chapter] = []
    for seconds, title in found:
        if chapters and seconds <= chapters[-1].start:
            break  # timestamps must ascend; later stray timestamps end the chapter list
        if duration and seconds >= duration:
            break
        chapters.append(Chapter(start=float(seconds), title=title))
    if len(chapters) < 3:
        return []
    for current, following in zip(chapters, chapters[1:]):
        current.end = following.start
    chapters[-1].end = float(duration) if duration else None
    if any(c.end is not None and c.end - c.start < 10 for c in chapters):
        return []
    return chapters


def chapter_at(chapters: list["Chapter"], position: float) -> int:
    index = -1
    for i, chapter in enumerate(chapters):
        if position + 0.25 >= chapter.start:
            index = i
        else:
            break
    return index


# ---------------------------------------------------------------- links
def parse_youtube_url(url: str) -> tuple[str, str, int] | None:
    """Map YouTube URLs to NovaTube targets: (kind, id, start_seconds)."""
    try:
        parsed = urlparse(url.strip())
    except ValueError:
        return None
    host = (parsed.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    if host.startswith("m."):
        host = host[2:]
    query = parse_qs(parsed.query)
    start = _start_param((query.get("t") or query.get("start") or [""])[0])
    path = parsed.path or ""
    if host == "youtu.be":
        vid = path.strip("/").split("/")[0]
        return ("video", vid, start) if _VIDEO_ID.match(vid) else None
    if host not in ("youtube.com", "music.youtube.com", "youtube-nocookie.com"):
        return None
    if path == "/watch" and query.get("v"):
        vid = query["v"][0]
        return ("video", vid, start) if _VIDEO_ID.match(vid) else None
    for prefix in ("/shorts/", "/live/", "/embed/", "/v/"):
        if path.startswith(prefix):
            vid = path[len(prefix):].split("/")[0]
            return ("video", vid, start) if _VIDEO_ID.match(vid) else None
    if path == "/playlist" and query.get("list"):
        return ("playlist", query["list"][0], 0)
    if path.startswith("/channel/"):
        return ("channel", path.split("/")[2], 0)
    if path.startswith("/@"):
        return ("handle", path.split("/")[1], 0)
    return None


def _start_param(value: str) -> int:
    if not value:
        return 0
    if value.isdigit():
        return int(value)
    match = re.fullmatch(r"(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?", value)
    if not match:
        return 0
    h, m, s = (int(g) if g else 0 for g in match.groups())
    return h * 3600 + m * 60 + s


def looks_like_video_id(text: str) -> bool:
    return bool(_VIDEO_ID.match(text.strip()))


SOCIAL_DOMAINS = {
    "twitter.com": "X / Twitter", "x.com": "X / Twitter", "instagram.com": "Instagram",
    "tiktok.com": "TikTok", "twitch.tv": "Twitch", "discord.gg": "Discord", "discord.com": "Discord",
    "github.com": "GitHub", "patreon.com": "Patreon", "facebook.com": "Facebook", "reddit.com": "Reddit",
    "linkedin.com": "LinkedIn", "threads.net": "Threads", "bsky.app": "Bluesky", "kick.com": "Kick",
    "steamcommunity.com": "Steam", "store.steampowered.com": "Steam", "ko-fi.com": "Ko-fi",
    "spotify.com": "Spotify", "soundcloud.com": "SoundCloud", "bandcamp.com": "Bandcamp",
}


def extract_links(text: str, limit: int = 12) -> list[tuple[str, str]]:
    """External links found in a channel description, labelled by service where recognisable."""
    seen, result = set(), []
    for match in _URL.finditer(text or ""):
        url = match.group(1).rstrip(".,;:!?")
        host = (urlparse(url).hostname or "").lower().removeprefix("www.")
        if not host or url in seen:
            continue
        seen.add(url)
        label = next((name for domain, name in SOCIAL_DOMAINS.items() if host == domain or host.endswith("." + domain)), host)
        result.append((label, url))
        if len(result) >= limit:
            break
    return result


def description_html(text: str, link_color: str, video_id: str = "") -> str:
    """Escape a plain-text description and turn URLs, #hashtags and timestamps into links.

    Link targets use NovaTube's internal scheme so the UI can route them:
    nova://seek/<seconds>, nova://hashtag/<tag>; ordinary URLs stay as-is.
    """
    text = text or ""
    tokens: list[tuple[int, int, str]] = []
    for m in _URL.finditer(text):
        url = m.group(1).rstrip(".,;:!?")
        tokens.append((m.start(), m.start() + len(url), "url"))
    for m in _HASHTAG.finditer(text):
        tokens.append((m.start(), m.end(), "tag"))
    for m in _TIMESTAMP.finditer(text):
        tokens.append((m.start(), m.end(), "time"))
    tokens.sort()
    out, pos, last_end = [], 0, -1
    style = f'style="color:{link_color}; text-decoration:none;"'
    for start, end, kind in tokens:
        if start < last_end:
            continue  # overlapping token (e.g. timestamp inside a URL)
        out.append(html.escape(text[pos:start]))
        chunk = text[start:end]
        if kind == "url":
            out.append(f'<a href="{html.escape(chunk, quote=True)}" {style}>{html.escape(_shorten(chunk))}</a>')
        elif kind == "tag":
            out.append(f'<a href="nova://hashtag/{html.escape(chunk[1:], quote=True)}" {style}>{html.escape(chunk)}</a>')
        else:
            secs = parse_timestamp(chunk)
            if secs is None:
                out.append(html.escape(chunk))
            else:
                out.append(f'<a href="nova://seek/{secs}" {style}>{html.escape(chunk)}</a>')
        pos = end
        last_end = end
    out.append(html.escape(text[pos:]))
    return "".join(out).replace("\n", "<br>")


def _shorten(url: str, limit: int = 60) -> str:
    shown = re.sub(r"^https?://(www\.)?", "", url)
    return shown if len(shown) <= limit else shown[: limit - 1] + "…"


def resize_ggpht(url: str, size: int) -> str:
    """Channel avatar URLs carry a size parameter (=s88-…); request the size we draw."""
    if not url:
        return url
    return re.sub(r"=s\d+(-|$)", lambda m: f"=s{size}{m.group(1)}", url, count=1)


def keywords_from_title(title: str, tags: list[str] | None = None, limit: int = 6) -> str:
    """Compact query for 'related' searches: tags first, then distinctive title words."""
    stop = {
        "the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "with", "is", "it", "my", "i", "we",
        "you", "this", "that", "how", "what", "why", "new", "vs", "at", "by", "from", "be", "are", "was",
        "official", "video", "episode", "part", "ep", "full", "hd", "4k",
    }
    words: list[str] = []
    for tag in (tags or [])[:3]:
        if 2 < len(tag) < 30 and tag.lower() not in words:
            words.append(tag.lower())
    for word in re.findall(r"[\w']+", title or "", re.UNICODE):
        w = word.lower()
        if len(w) > 2 and w not in stop and not w.isdigit() and w not in words:
            words.append(w)
    return " ".join(words[:limit])
