"""Data models built from YouTube Data API v3 resources (and RSS entries)."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields
from typing import Any, Generic, TypeVar

from novatube.services.youtube import parsing

T = TypeVar("T")


def _int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _thumbs(snippet: dict[str, Any]) -> dict[str, str]:
    result = {}
    for key, value in (snippet.get("thumbnails") or {}).items():
        url = value.get("url") if isinstance(value, dict) else None
        if url:
            result[key] = url
    return result


class _Serializable:
    def to_dict(self) -> dict[str, Any]:
        return asdict(self)  # type: ignore[arg-type]

    @classmethod
    def from_dict(cls, data: dict[str, Any]):
        names = {f.name for f in fields(cls)}  # type: ignore[arg-type]
        return cls(**{k: v for k, v in (data or {}).items() if k in names})


@dataclass
class Video(_Serializable):
    id: str
    title: str = ""
    channel_id: str = ""
    channel_title: str = ""
    description: str = ""
    published_at: str = ""
    duration: int | None = None
    view_count: int | None = None
    like_count: int | None = None
    comment_count: int | None = None
    thumbnails: dict[str, str] = field(default_factory=dict)
    tags: list[str] = field(default_factory=list)
    category_id: str = ""
    live: str = "none"            # none | live | upcoming
    definition: str = ""          # hd | sd
    caption: bool = False
    license: str = ""
    embeddable: bool = True
    made_for_kids: bool = False
    scheduled_start: str = ""
    channel_avatar: str = ""
    short: bool = False
    detailed: bool = False        # True once filled from videos.list
    source: str = ""              # recommendation source (local only)
    playlist_item_id: str = ""    # set when listed from a YouTube playlist

    @property
    def url(self) -> str:
        return f"https://www.youtube.com/watch?v={self.id}"

    @property
    def is_live(self) -> bool:
        return self.live == "live"

    @property
    def is_upcoming(self) -> bool:
        return self.live == "upcoming"

    @property
    def is_short(self) -> bool:
        return self.short or (self.duration is not None and 0 < self.duration <= 60)

    def thumbnail(self, width: int = 320) -> str:
        return best_thumbnail(self.thumbnails, width, fallback_video_id=self.id)

    @classmethod
    def from_api(cls, item: dict[str, Any]) -> "Video":
        sn = item.get("snippet") or {}
        cd = item.get("contentDetails") or {}
        st = item.get("statistics") or {}
        status = item.get("status") or {}
        live = item.get("liveStreamingDetails") or {}
        live_state = sn.get("liveBroadcastContent") or "none"
        return cls(
            id=item.get("id", ""),
            title=sn.get("title", ""),
            channel_id=sn.get("channelId", ""),
            channel_title=sn.get("channelTitle", ""),
            description=sn.get("description", ""),
            published_at=sn.get("publishedAt", ""),
            duration=parsing.parse_iso_duration(cd.get("duration")) if cd.get("duration") else None,
            view_count=_int(st.get("viewCount")),
            like_count=_int(st.get("likeCount")),
            comment_count=_int(st.get("commentCount")),
            thumbnails=_thumbs(sn),
            tags=list(sn.get("tags") or []),
            category_id=sn.get("categoryId", ""),
            live=live_state if live_state in ("live", "upcoming") else "none",
            definition=cd.get("definition", ""),
            caption=str(cd.get("caption", "")).lower() == "true",
            license=status.get("license", ""),
            embeddable=bool(status.get("embeddable", True)),
            made_for_kids=bool(status.get("madeForKids", False)),
            scheduled_start=live.get("scheduledStartTime", ""),
            detailed=True,
        )

    @classmethod
    def from_search(cls, item: dict[str, Any]) -> "Video":
        sn = item.get("snippet") or {}
        live_state = sn.get("liveBroadcastContent") or "none"
        return cls(
            id=(item.get("id") or {}).get("videoId", ""),
            title=parsing.unescape(sn.get("title", "")),
            channel_id=sn.get("channelId", ""),
            channel_title=parsing.unescape(sn.get("channelTitle", "")),
            description=parsing.unescape(sn.get("description", "")),
            published_at=sn.get("publishedAt", ""),
            thumbnails=_thumbs(sn),
            live=live_state if live_state in ("live", "upcoming") else "none",
        )

    @classmethod
    def from_playlist_item(cls, item: dict[str, Any]) -> "Video":
        sn = item.get("snippet") or {}
        cd = item.get("contentDetails") or {}
        return cls(
            id=cd.get("videoId") or (sn.get("resourceId") or {}).get("videoId", ""),
            playlist_item_id=item.get("id", ""),
            title=sn.get("title", ""),
            channel_id=sn.get("videoOwnerChannelId", "") or sn.get("channelId", ""),
            channel_title=sn.get("videoOwnerChannelTitle", "") or sn.get("channelTitle", ""),
            description=sn.get("description", ""),
            published_at=cd.get("videoPublishedAt", "") or sn.get("publishedAt", ""),
            thumbnails=_thumbs(sn),
        )

    def merged_with(self, detail: "Video") -> "Video":
        """Combine a lightweight record (search/RSS) with a detailed one, keeping local flags."""
        data = detail.to_dict()
        data["source"] = self.source or detail.source
        data["short"] = self.short or detail.short
        data["playlist_item_id"] = self.playlist_item_id or detail.playlist_item_id
        data["channel_avatar"] = detail.channel_avatar or self.channel_avatar
        if not data.get("thumbnails"):
            data["thumbnails"] = self.thumbnails
        return Video.from_dict(data)


@dataclass
class Channel(_Serializable):
    id: str
    title: str = ""
    handle: str = ""
    description: str = ""
    published_at: str = ""
    country: str = ""
    thumbnails: dict[str, str] = field(default_factory=dict)
    banner: str = ""
    subscriber_count: int | None = None
    hidden_subscribers: bool = False
    video_count: int | None = None
    view_count: int | None = None
    uploads_playlist: str = ""
    trailer: str = ""
    keywords: str = ""

    @property
    def url(self) -> str:
        return f"https://www.youtube.com/{self.handle}" if self.handle.startswith("@") else f"https://www.youtube.com/channel/{self.id}"

    def avatar(self, size: int = 88) -> str:
        url = self.thumbnails.get("high") or self.thumbnails.get("medium") or self.thumbnails.get("default", "")
        return parsing.resize_ggpht(url, size) if url else ""

    def banner_url(self, width: int = 2120) -> str:
        if not self.banner:
            return ""
        # Documented banner URLs accept Google image sizing parameters; request a desktop-width crop.
        return f"{self.banner}=w{width}-fcrop64=1,00005a57ffffa5a8-k-c0xffffffff-no-nd-rj"

    @classmethod
    def from_api(cls, item: dict[str, Any]) -> "Channel":
        sn = item.get("snippet") or {}
        st = item.get("statistics") or {}
        cd = item.get("contentDetails") or {}
        br = item.get("brandingSettings") or {}
        br_channel = br.get("channel") or {}
        br_image = br.get("image") or {}
        handle = sn.get("customUrl", "")
        if handle and not handle.startswith("@"):
            handle = "@" + handle
        return cls(
            id=item.get("id", ""),
            title=sn.get("title", ""),
            handle=handle,
            description=sn.get("description", ""),
            published_at=sn.get("publishedAt", ""),
            country=sn.get("country", ""),
            thumbnails=_thumbs(sn),
            banner=br_image.get("bannerExternalUrl", ""),
            subscriber_count=None if st.get("hiddenSubscriberCount") else _int(st.get("subscriberCount")),
            hidden_subscribers=bool(st.get("hiddenSubscriberCount", False)),
            video_count=_int(st.get("videoCount")),
            view_count=_int(st.get("viewCount")),
            uploads_playlist=(cd.get("relatedPlaylists") or {}).get("uploads", ""),
            trailer=br_channel.get("unsubscribedTrailer", ""),
            keywords=br_channel.get("keywords", ""),
        )

    @classmethod
    def from_search(cls, item: dict[str, Any]) -> "Channel":
        sn = item.get("snippet") or {}
        return cls(
            id=(item.get("id") or {}).get("channelId", "") or sn.get("channelId", ""),
            title=parsing.unescape(sn.get("title", "")),
            description=parsing.unescape(sn.get("description", "")),
            published_at=sn.get("publishedAt", ""),
            thumbnails=_thumbs(sn),
        )


@dataclass
class Playlist(_Serializable):
    id: str
    title: str = ""
    description: str = ""
    channel_id: str = ""
    channel_title: str = ""
    published_at: str = ""
    thumbnails: dict[str, str] = field(default_factory=dict)
    item_count: int | None = None
    privacy: str = ""

    @property
    def url(self) -> str:
        return f"https://www.youtube.com/playlist?list={self.id}"

    def thumbnail(self, width: int = 320) -> str:
        return best_thumbnail(self.thumbnails, width)

    @classmethod
    def from_api(cls, item: dict[str, Any]) -> "Playlist":
        sn = item.get("snippet") or {}
        return cls(
            id=item.get("id", ""),
            title=sn.get("title", ""),
            description=sn.get("description", ""),
            channel_id=sn.get("channelId", ""),
            channel_title=sn.get("channelTitle", ""),
            published_at=sn.get("publishedAt", ""),
            thumbnails=_thumbs(sn),
            item_count=_int((item.get("contentDetails") or {}).get("itemCount")),
            privacy=(item.get("status") or {}).get("privacyStatus", ""),
        )

    @classmethod
    def from_search(cls, item: dict[str, Any]) -> "Playlist":
        sn = item.get("snippet") or {}
        return cls(
            id=(item.get("id") or {}).get("playlistId", ""),
            title=parsing.unescape(sn.get("title", "")),
            description=parsing.unescape(sn.get("description", "")),
            channel_id=sn.get("channelId", ""),
            channel_title=parsing.unescape(sn.get("channelTitle", "")),
            published_at=sn.get("publishedAt", ""),
            thumbnails=_thumbs(sn),
        )


@dataclass
class SearchItem:
    kind: str  # video | channel | playlist
    video: Video | None = None
    channel: Channel | None = None
    playlist: Playlist | None = None

    @property
    def key(self) -> str:
        obj = self.video or self.channel or self.playlist
        return f"{self.kind}:{obj.id if obj else ''}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "video": self.video.to_dict() if self.video else None,
            "channel": self.channel.to_dict() if self.channel else None,
            "playlist": self.playlist.to_dict() if self.playlist else None,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SearchItem":
        return cls(
            kind=data["kind"],
            video=Video.from_dict(data["video"]) if data.get("video") else None,
            channel=Channel.from_dict(data["channel"]) if data.get("channel") else None,
            playlist=Playlist.from_dict(data["playlist"]) if data.get("playlist") else None,
        )


@dataclass
class Page(Generic[T]):
    items: list[T]
    next_page_token: str = ""
    total_results: int | None = None

    @property
    def has_more(self) -> bool:
        return bool(self.next_page_token)


@dataclass
class ChannelSection(_Serializable):
    id: str
    type: str
    title: str = ""
    position: int = 0
    playlist_ids: list[str] = field(default_factory=list)
    channel_ids: list[str] = field(default_factory=list)

    @classmethod
    def from_api(cls, item: dict[str, Any]) -> "ChannelSection":
        sn = item.get("snippet") or {}
        cd = item.get("contentDetails") or {}
        return cls(
            id=item.get("id", ""),
            type=sn.get("type", ""),
            title=sn.get("title", "") or "",
            position=int(sn.get("position", 0) or 0),
            playlist_ids=list(cd.get("playlists") or []),
            channel_ids=list(cd.get("channels") or []),
        )


@dataclass
class Category(_Serializable):
    id: str
    title: str
    assignable: bool = True


@dataclass
class Chapter:
    start: float
    title: str
    end: float | None = None


def best_thumbnail(thumbs: dict[str, str], width: int, fallback_video_id: str = "") -> str:
    """Pick the smallest thumbnail that covers ``width`` device pixels.

    high/standard are 4:3 with letterboxing; NovaTube paints thumbnails with a centered 16:9
    crop, which removes those bars.
    """
    order = [("default", 120), ("medium", 320), ("high", 480), ("standard", 640), ("maxres", 1280)]
    available = [(k, w) for k, w in order if thumbs.get(k)]
    if not available:
        return f"https://i.ytimg.com/vi/{fallback_video_id}/hqdefault.jpg" if fallback_video_id else ""
    for key, w in available:
        if w >= width:
            return thumbs[key]
    return thumbs[available[-1][0]]
