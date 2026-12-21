"""High-level YouTube access: caching, request de-duplication and model conversion.

All methods are blocking and meant to run on worker threads (see TaskRunner). Results are
cached in SQLite with a TTL; when the network or quota fails, a stale cached copy is
returned instead (and ``events.stale`` fires so the UI can say so).
"""
from __future__ import annotations

import json
import logging
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any, Callable, Iterable

from PySide6.QtCore import QLocale, QObject, Signal

from novatube.app.settings import Settings
from novatube.database.repository import ApiCacheRepository
from novatube.services.http import HttpClient, NetworkError
from novatube.services.youtube import parsing, rss
from novatube.services.youtube.api import YouTubeApi
from novatube.services.youtube.errors import (
    ApiError, AuthRequiredError, NotFoundError, QuotaExceededError, YouTubeError,
)
from novatube.services.youtube.models import (
    Category, Channel, ChannelSection, Page, Playlist, SearchItem, Video,
)

log = logging.getLogger(__name__)

VIDEO_PARTS = "snippet,contentDetails,statistics,status,liveStreamingDetails"
CHANNEL_PARTS = "snippet,statistics,brandingSettings,contentDetails"
SUGGEST_URL = "https://suggestqueries.google.com/complete/search"

TTL_VIDEO = 2 * 3600
TTL_CHANNEL = 6 * 3600
TTL_TRENDING = 30 * 60
TTL_SEARCH = 60 * 60
TTL_PLAYLIST_ITEMS = 15 * 60
TTL_RSS = 20 * 60


class ServiceEvents(QObject):
    stale = Signal(str)          # "offline" | "quota" | "error"
    quota = Signal(int)          # estimated units used today
    account_changed = Signal()


def _chunks(items: list[str], size: int) -> Iterable[list[str]]:
    for i in range(0, len(items), size):
        yield items[i:i + size]


class YouTubeService:
    demo = False

    def __init__(self, api: YouTubeApi, cache: ApiCacheRepository, http: HttpClient, settings: Settings | None,
                 events: ServiceEvents | None = None):
        self.api = api
        self.cache = cache
        self.http = http
        self.settings = settings
        self.events = events or ServiceEvents()
        self._inflight: dict[str, Future] = {}
        self._lock = threading.Lock()
        self._feed_pool = ThreadPoolExecutor(max_workers=6, thread_name_prefix="nova-feed")
        self._suggest_cache: dict[str, list[str]] = {}
        self._region, self._hl = self._locale_defaults()
        api.quota.listeners.append(self._emit_quota)
        if settings is not None:
            settings.changed.connect(self._on_setting)

    # ------------------------------------------------------------------ settings
    def _locale_defaults(self) -> tuple[str, str]:
        name = QLocale.system().name()  # e.g. "ro_RO"
        lang, _, country = name.partition("_")
        region = (self.settings.get("interface.region") if self.settings else "") or country or "US"
        hl = (self.settings.get("interface.language") if self.settings else "") or lang or "en"
        return region.upper()[:2], hl

    def _on_setting(self, key: str, _value) -> None:
        if key in ("interface.region", "interface.language"):
            self._region, self._hl = self._locale_defaults()

    @property
    def region(self) -> str:
        return self._region

    @property
    def hl(self) -> str:
        return self._hl

    @property
    def safe_search(self) -> str:
        return (self.settings.get("search.safe_search") if self.settings else "moderate") or "moderate"

    def is_configured(self) -> bool:
        return self.api.has_credentials()

    def quota_used_today(self) -> int:
        return self.api.quota.used_today()

    def _emit_quota(self, used: int) -> None:
        try:
            self.events.quota.emit(used)
        except RuntimeError:
            pass

    # ------------------------------------------------------------------ caching
    def _dedup(self, key: str, fetch: Callable[[], Any]) -> Any:
        with self._lock:
            fut = self._inflight.get(key)
            owner = fut is None
            if owner:
                fut = Future()
                self._inflight[key] = fut
        if not owner:
            return fut.result(timeout=90)
        try:
            value = fetch()
        except BaseException as exc:
            fut.set_exception(exc)
            raise
        else:
            fut.set_result(value)
            return value
        finally:
            with self._lock:
                self._inflight.pop(key, None)

    def _cached(self, key: str, ttl: float, fetch: Callable[[], Any], stale_ok: bool = True) -> Any:
        hit = self.cache.get(key)
        if hit is not None and hit[1] > time.time():
            return hit[0]
        try:
            value = self._dedup(key, fetch)
        except (NetworkError, QuotaExceededError) as exc:
            if stale_ok and hit is not None:
                self._signal_stale("offline" if isinstance(exc, NetworkError) else "quota")
                return hit[0]
            raise
        except ApiError as exc:
            if stale_ok and hit is not None and exc.status >= 500:
                self._signal_stale("error")
                return hit[0]
            raise
        try:
            self.cache.set(key, value, ttl)
        except Exception:
            log.exception("Cache write failed for %s", key)
        return value

    def _signal_stale(self, reason: str) -> None:
        try:
            self.events.stale.emit(reason)
        except RuntimeError:
            pass

    def invalidate(self, prefix: str) -> None:
        self.cache.delete_prefix(prefix)

    def clear_account_cache(self) -> None:
        self.cache.delete_prefix("mine:")

    # ------------------------------------------------------------------ videos
    def videos(self, ids: Iterable[str]) -> list[Video]:
        ids = [i for i in dict.fromkeys(ids) if i]
        found: dict[str, dict] = {}
        missing: list[str] = []
        now = time.time()
        stale: dict[str, dict] = {}
        for vid in ids:
            hit = self.cache.get(f"video:{vid}")
            if hit is not None and hit[1] > now:
                found[vid] = hit[0]
            else:
                missing.append(vid)
                if hit is not None:
                    stale[vid] = hit[0]
        failure: BaseException | None = None
        for chunk in _chunks(missing, 50):
            key = "videos:" + ",".join(chunk)
            try:
                data = self._dedup(key, lambda c=chunk: self.api.call(
                    "videos.list", {"part": VIDEO_PARTS, "id": ",".join(c), "maxResults": 50}))
            except (NetworkError, QuotaExceededError) as exc:
                failure = exc
                for vid in chunk:
                    if vid in stale:
                        found[vid] = stale[vid]
                continue
            for item in data.get("items", []):
                video = Video.from_api(item).to_dict()
                found[video["id"]] = video
                self.cache.set(f"video:{video['id']}", video, TTL_VIDEO)
        if failure is not None:
            if not found and ids:
                raise failure
            self._signal_stale("offline" if isinstance(failure, NetworkError) else "quota")
        return [Video.from_dict(found[i]) for i in ids if i in found]

    def video(self, video_id: str) -> Video:
        result = self.videos([video_id])
        if not result:
            raise NotFoundError("Video not found", reason="videoNotFound", status=404)
        video = result[0]
        self.attach_avatars([video])
        return video

    def enrich(self, videos: list[Video]) -> list[Video]:
        """Fill durations/statistics for lightweight records (RSS, search)."""
        need = [v.id for v in videos if not v.detailed]
        if need:
            try:
                detail = {v.id: v for v in self.videos(need)}
            except (YouTubeError, NetworkError):
                detail = {}
            videos = [v.merged_with(detail[v.id]) if v.id in detail else v for v in videos]
        return videos

    def _store_videos(self, items: list[dict]) -> None:
        for item in items:
            try:
                self.cache.set(f"video:{item['id']}", item, TTL_VIDEO)
            except Exception:
                pass

    def trending(self, category_id: str = "", page_token: str = "", max_results: int = 24) -> Page[Video]:
        key = f"trending:{self.region}:{category_id}:{page_token}:{max_results}"

        def fetch():
            data = self.api.call("videos.list", {
                "part": VIDEO_PARTS, "chart": "mostPopular", "regionCode": self.region,
                "videoCategoryId": category_id or None, "maxResults": max_results, "pageToken": page_token or None,
            })
            items = [Video.from_api(i).to_dict() for i in data.get("items", [])]
            self._store_videos(items)
            return {"items": items, "next": data.get("nextPageToken", ""),
                    "total": (data.get("pageInfo") or {}).get("totalResults")}

        raw = self._cached(key, TTL_TRENDING, fetch)
        videos = self.attach_avatars([Video.from_dict(d) for d in raw["items"]])
        return Page(videos, raw.get("next", ""), raw.get("total"))

    def categories(self) -> list[Category]:
        def fetch():
            data = self.api.call("videoCategories.list", {"part": "snippet", "regionCode": self.region, "hl": self.hl})
            return [{"id": i["id"], "title": i["snippet"]["title"], "assignable": i["snippet"].get("assignable", True)}
                    for i in data.get("items", [])]

        return [Category.from_dict(d) for d in self._cached(f"categories:{self.region}:{self.hl}", 7 * 86400, fetch)]

    # ------------------------------------------------------------------ channels
    def channels(self, ids: Iterable[str]) -> list[Channel]:
        ids = [i for i in dict.fromkeys(ids) if i]
        found: dict[str, dict] = {}
        missing: list[str] = []
        now = time.time()
        for cid in ids:
            hit = self.cache.get(f"channel:{cid}")
            if hit is not None and hit[1] > now:
                found[cid] = hit[0]
            else:
                missing.append(cid)
                if hit is not None:
                    found[cid] = hit[0]  # provisional stale value, replaced below when fresh data arrives
        for chunk in _chunks(missing, 50):
            try:
                data = self._dedup("channels:" + ",".join(chunk), lambda c=chunk: self.api.call(
                    "channels.list", {"part": CHANNEL_PARTS, "id": ",".join(c), "maxResults": 50}))
            except (NetworkError, QuotaExceededError):
                if not found:
                    raise
                continue
            for item in data.get("items", []):
                channel = Channel.from_api(item).to_dict()
                found[channel["id"]] = channel
                self.cache.set(f"channel:{channel['id']}", channel, TTL_CHANNEL)
        return [Channel.from_dict(found[i]) for i in ids if i in found]

    def channel(self, channel_id: str) -> Channel:
        result = self.channels([channel_id])
        if not result:
            raise NotFoundError("Channel not found", reason="channelNotFound", status=404)
        return result[0]

    def channel_by_handle(self, handle: str) -> Channel:
        handle = handle if handle.startswith("@") else "@" + handle

        def fetch():
            data = self.api.call("channels.list", {"part": CHANNEL_PARTS, "forHandle": handle})
            items = data.get("items") or []
            if not items:
                raise NotFoundError("Channel not found", reason="channelNotFound", status=404)
            channel = Channel.from_api(items[0]).to_dict()
            self.cache.set(f"channel:{channel['id']}", channel, TTL_CHANNEL)
            return channel

        return Channel.from_dict(self._cached(f"handle:{handle.lower()}", TTL_CHANNEL, fetch))

    def attach_avatars(self, videos: list[Video]) -> list[Video]:
        ids = list({v.channel_id for v in videos if v.channel_id and not v.channel_avatar})
        if not ids:
            return videos
        try:
            avatars = {c.id: c.avatar(88) for c in self.channels(ids)}
        except (YouTubeError, NetworkError):
            return videos
        for video in videos:
            if not video.channel_avatar:
                video.channel_avatar = avatars.get(video.channel_id, "")
        return videos

    def channel_sections(self, channel_id: str) -> list[ChannelSection]:
        def fetch():
            data = self.api.call("channelSections.list", {"part": "snippet,contentDetails", "channelId": channel_id})
            return [ChannelSection.from_api(i).to_dict() for i in data.get("items", [])]

        sections = [ChannelSection.from_dict(d) for d in self._cached(f"sections:{channel_id}", 12 * 3600, fetch)]
        return sorted(sections, key=lambda s: s.position)

    def channel_playlists(self, channel_id: str, page_token: str = "", max_results: int = 24) -> Page[Playlist]:
        def fetch():
            data = self.api.call("playlists.list", {
                "part": "snippet,contentDetails", "channelId": channel_id,
                "maxResults": max_results, "pageToken": page_token or None,
            })
            return {"items": [Playlist.from_api(i).to_dict() for i in data.get("items", [])],
                    "next": data.get("nextPageToken", ""), "total": (data.get("pageInfo") or {}).get("totalResults")}

        raw = self._cached(f"chplaylists:{channel_id}:{page_token}:{max_results}", 6 * 3600, fetch)
        return Page([Playlist.from_dict(d) for d in raw["items"]], raw.get("next", ""), raw.get("total"))

    def playlist(self, playlist_id: str) -> Playlist:
        def fetch():
            data = self.api.call("playlists.list", {"part": "snippet,contentDetails,status", "id": playlist_id})
            items = data.get("items") or []
            if not items:
                raise NotFoundError("Playlist not found", reason="playlistNotFound", status=404)
            return Playlist.from_api(items[0]).to_dict()

        return Playlist.from_dict(self._cached(f"playlist:{playlist_id}", 6 * 3600, fetch))

    def playlists(self, ids: list[str]) -> list[Playlist]:
        ids = [i for i in dict.fromkeys(ids) if i]
        if not ids:
            return []

        def fetch():
            out = []
            for chunk in _chunks(ids, 50):
                data = self.api.call("playlists.list", {"part": "snippet,contentDetails", "id": ",".join(chunk), "maxResults": 50})
                out.extend(Playlist.from_api(i).to_dict() for i in data.get("items", []))
            return out

        return [Playlist.from_dict(d) for d in self._cached("playlists:" + ",".join(ids), 6 * 3600, fetch)]

    def playlist_videos(self, playlist_id: str, page_token: str = "", max_results: int = 24,
                        mine: bool = False) -> Page[Video]:
        prefix = "mine:plitems" if mine else "plitems"

        def fetch():
            data = self.api.call("playlistItems.list", {
                "part": "snippet,contentDetails,status", "playlistId": playlist_id,
                "maxResults": max_results, "pageToken": page_token or None,
            }, auth="required" if mine else "auto")
            items = []
            for item in data.get("items", []):
                privacy = (item.get("status") or {}).get("privacyStatus", "public")
                if privacy == "private" and not mine:
                    continue
                video = Video.from_playlist_item(item)
                if video.id and video.title not in ("Deleted video", "Private video"):
                    items.append(video.to_dict())
            return {"items": items, "next": data.get("nextPageToken", ""),
                    "total": (data.get("pageInfo") or {}).get("totalResults")}

        raw = self._cached(f"{prefix}:{playlist_id}:{page_token}:{max_results}", TTL_PLAYLIST_ITEMS, fetch)
        videos = self.attach_avatars(self.enrich([Video.from_dict(d) for d in raw["items"]]))
        return Page(videos, raw.get("next", ""), raw.get("total"))

    @staticmethod
    def _derived_playlist(channel_id: str, prefix: str) -> str:
        return prefix + channel_id[2:] if channel_id.startswith("UC") else ""

    def channel_videos(self, channel_id: str, page_token: str = "", long_form: bool = True) -> Page[Video]:
        """Uploads newest-first. Uses the long-form uploads list (UULF…) when YouTube provides it."""
        if long_form:
            pid = self._derived_playlist(channel_id, "UULF")
            if pid:
                try:
                    return self.playlist_videos(pid, page_token)
                except NotFoundError:
                    pass
        pid = self._derived_playlist(channel_id, "UU") or self.channel(channel_id).uploads_playlist
        return self.playlist_videos(pid, page_token)

    def channel_shorts(self, channel_id: str, page_token: str = "") -> Page[Video]:
        """Shorts via the channel's shorts list (UUSH…); empty page when the channel has none."""
        pid = self._derived_playlist(channel_id, "UUSH")
        if not pid:
            return Page([])
        try:
            page = self.playlist_videos(pid, page_token)
        except NotFoundError:
            return Page([])
        for video in page.items:
            video.short = True
        return page

    def channel_popular(self, channel_id: str, page_token: str = "") -> Page[Video]:
        page = self.search("", kind="video", order="viewCount", channel_id=channel_id, page_token=page_token)
        return Page([i.video for i in page.items if i.video], page.next_page_token, page.total_results)

    # ------------------------------------------------------------------ search
    def search(self, query: str, *, kind: str = "video", order: str = "relevance", published_after: str = "",
               duration: str = "", page_token: str = "", channel_id: str = "", event_type: str = "",
               category_id: str = "", max_results: int = 20) -> Page[SearchItem]:
        params: dict[str, Any] = {
            "part": "snippet", "q": query or None,
            "type": "video,channel,playlist" if kind == "all" else kind,
            "order": order, "maxResults": max_results, "pageToken": page_token or None,
            "regionCode": self.region, "relevanceLanguage": self.hl, "safeSearch": self.safe_search,
            "publishedAfter": published_after or None, "channelId": channel_id or None,
        }
        if kind == "video":
            params["videoDuration"] = duration or None
            params["eventType"] = event_type or None
            params["videoCategoryId"] = category_id or None
        key = "search:" + json.dumps({k: v for k, v in params.items() if v is not None}, sort_keys=True)

        def fetch():
            data = self.api.call("search.list", params)
            items = []
            for item in data.get("items", []):
                kind_id = (item.get("id") or {}).get("kind", "")
                if kind_id.endswith("video"):
                    items.append(SearchItem("video", video=Video.from_search(item)).to_dict())
                elif kind_id.endswith("channel"):
                    items.append(SearchItem("channel", channel=Channel.from_search(item)).to_dict())
                elif kind_id.endswith("playlist"):
                    items.append(SearchItem("playlist", playlist=Playlist.from_search(item)).to_dict())
            return {"items": items, "next": data.get("nextPageToken", ""),
                    "total": (data.get("pageInfo") or {}).get("totalResults")}

        raw = self._cached(key, TTL_SEARCH, fetch)
        items = [SearchItem.from_dict(d) for d in raw["items"]]
        self._enrich_search(items)
        return Page(items, raw.get("next", ""), raw.get("total"))

    def _enrich_search(self, items: list[SearchItem]) -> None:
        videos = [i.video for i in items if i.video]
        if videos:
            detailed = {v.id: v for v in self.enrich(videos)}
            for item in items:
                if item.video and item.video.id in detailed:
                    item.video = detailed[item.video.id]
            self.attach_avatars([i.video for i in items if i.video])
        channel_ids = [i.channel.id for i in items if i.channel]
        if channel_ids:
            try:
                detail = {c.id: c for c in self.channels(channel_ids)}
            except (YouTubeError, NetworkError):
                detail = {}
            for item in items:
                if item.channel and item.channel.id in detail:
                    item.channel = detail[item.channel.id]
        playlist_ids = [i.playlist.id for i in items if i.playlist]
        if playlist_ids:
            try:
                detail_pl = {p.id: p for p in self.playlists(playlist_ids)}
            except (YouTubeError, NetworkError):
                detail_pl = {}
            for item in items:
                if item.playlist and item.playlist.id in detail_pl:
                    item.playlist = detail_pl[item.playlist.id]

    def related(self, video: Video, max_results: int = 16) -> list[Video]:
        """'Related' list built from a keyword search (YouTube retired relatedToVideoId in 2023)."""
        query = parsing.keywords_from_title(video.title, video.tags) or video.channel_title

        def fetch():
            page = self.search(query, kind="video", max_results=min(25, max_results + 4))
            return [i.video.to_dict() for i in page.items if i.video and i.video.id != video.id][:max_results]

        return [Video.from_dict(d) for d in self._cached(f"related:{video.id}", 24 * 3600, fetch)]

    def live_now(self, query: str = "", max_results: int = 24) -> list[Video]:
        page = self.search(query, kind="video", event_type="live", order="viewCount", max_results=max_results)
        return [i.video for i in page.items if i.video]

    # ------------------------------------------------------------------ RSS (quota-free)
    def channel_feed(self, channel_id: str) -> list[Video]:
        def fetch():
            response = self.http.get(rss.FEED_URL, params={"channel_id": channel_id})
            if response.status_code == 404:
                return []
            if response.status_code != 200:
                raise ApiError(f"Feed HTTP {response.status_code}", status=response.status_code)
            return [v.to_dict() for v in rss.parse_feed(response.content)]

        return [Video.from_dict(d) for d in self._cached(f"rss:{channel_id}", TTL_RSS, fetch)]

    def _safe_feed(self, channel_id: str) -> list[Video]:
        try:
            return self.channel_feed(channel_id)
        except Exception as exc:  # feeds are best-effort
            log.debug("Feed for %s failed: %s", channel_id, exc)
            return []

    def feeds(self, channel_ids: Iterable[str], per_channel: int = 15) -> list[Video]:
        futures = [self._feed_pool.submit(self._safe_feed, cid) for cid in dict.fromkeys(channel_ids) if cid]
        videos: list[Video] = []
        for fut in futures:
            try:
                videos.extend(fut.result(timeout=60)[:per_channel])
            except Exception:
                continue
        return videos

    # ------------------------------------------------------------------ suggestions
    def suggestions(self, query: str) -> list[str]:
        q = " ".join(query.split())
        if not q:
            return []
        if q in self._suggest_cache:
            return self._suggest_cache[q]
        response = self.http.get(SUGGEST_URL, params={"client": "firefox", "ds": "yt", "q": q, "hl": self.hl},
                                 timeout=(3, 4))
        if response.status_code != 200:
            return []
        try:
            text = response.content.decode(response.encoding or "utf-8", errors="replace")
            data = json.loads(text)
            result = [s for s in data[1] if isinstance(s, str)][:10]
        except (ValueError, IndexError, TypeError):
            result = []
        if len(self._suggest_cache) > 300:
            self._suggest_cache.clear()
        self._suggest_cache[q] = result
        return result

    # ------------------------------------------------------------------ account (OAuth)
    def my_channel(self) -> Channel:
        def fetch():
            data = self.api.call("channels.list", {"part": CHANNEL_PARTS, "mine": "true"}, auth="required")
            items = data.get("items") or []
            if not items:
                raise NotFoundError("This Google account doesn't have a YouTube channel yet.")
            return Channel.from_api(items[0]).to_dict()

        return Channel.from_dict(self._cached("mine:channel", 3600, fetch))

    def subscriptions(self, page_token: str = "", order: str = "relevance") -> Page[Channel]:
        def fetch():
            data = self.api.call("subscriptions.list", {
                "part": "snippet", "mine": "true", "maxResults": 50, "order": order, "pageToken": page_token or None,
            }, auth="required")
            items = []
            for item in data.get("items", []):
                sn = item.get("snippet") or {}
                cid = (sn.get("resourceId") or {}).get("channelId", "")
                if not cid:
                    continue
                self.cache.set(f"mine:subid:{cid}", item.get("id", ""), 3600)
                items.append(Channel(
                    id=cid, title=sn.get("title", ""), description=sn.get("description", ""),
                    thumbnails={k: v.get("url", "") for k, v in (sn.get("thumbnails") or {}).items()},
                ).to_dict())
            return {"items": items, "next": data.get("nextPageToken", ""),
                    "total": (data.get("pageInfo") or {}).get("totalResults")}

        raw = self._cached(f"mine:subs:{order}:{page_token}", 3600, fetch)
        return Page([Channel.from_dict(d) for d in raw["items"]], raw.get("next", ""), raw.get("total"))

    def all_subscriptions(self, limit: int = 300) -> list[Channel]:
        def fetch():
            out, token = [], ""
            while len(out) < limit:
                page = self.subscriptions(token)
                out.extend(c.to_dict() for c in page.items)
                if not page.next_page_token:
                    break
                token = page.next_page_token
            return out[:limit]

        return [Channel.from_dict(d) for d in self._cached("mine:subs:all", 3600, fetch)]

    def subscription_id(self, channel_id: str) -> str:
        def fetch():
            data = self.api.call("subscriptions.list", {"part": "id", "mine": "true", "forChannelId": channel_id},
                                 auth="required")
            items = data.get("items") or []
            return items[0].get("id", "") if items else ""

        return self._cached(f"mine:subid:{channel_id}", 3600, fetch, stale_ok=False) or ""

    def subscribe(self, channel_id: str) -> str:
        try:
            data = self.api.call("subscriptions.insert", {"part": "snippet"}, body={
                "snippet": {"resourceId": {"kind": "youtube#channel", "channelId": channel_id}}}, auth="required")
            sub_id = data.get("id", "")
        except ApiError as exc:
            if exc.reason != "subscriptionDuplicate":
                raise
            self.cache.delete(f"mine:subid:{channel_id}")
            sub_id = self.subscription_id(channel_id)
        self.cache.set(f"mine:subid:{channel_id}", sub_id, 3600)
        self.cache.delete_prefix("mine:subs:")
        return sub_id

    def unsubscribe(self, channel_id: str) -> None:
        sub_id = self.subscription_id(channel_id)
        if sub_id:
            self.api.call("subscriptions.delete", {"id": sub_id}, auth="required")
        self.cache.set(f"mine:subid:{channel_id}", "", 3600)
        self.cache.delete_prefix("mine:subs:")

    def rating(self, video_id: str) -> str:
        data = self.api.call("videos.getRating", {"id": video_id}, auth="required")
        items = data.get("items") or []
        rating = items[0].get("rating", "none") if items else "none"
        return rating if rating in ("like", "dislike") else "none"

    def rate(self, video_id: str, rating: str) -> None:
        self.api.call("videos.rate", {"id": video_id, "rating": rating}, auth="required")
        self.cache.delete_prefix("mine:liked:")

    def liked_videos(self, page_token: str = "") -> Page[Video]:
        def fetch():
            data = self.api.call("videos.list", {"part": VIDEO_PARTS, "myRating": "like", "maxResults": 24,
                                                 "pageToken": page_token or None}, auth="required")
            return {"items": [Video.from_api(i).to_dict() for i in data.get("items", [])],
                    "next": data.get("nextPageToken", ""), "total": (data.get("pageInfo") or {}).get("totalResults")}

        raw = self._cached(f"mine:liked:{page_token}", 300, fetch)
        return Page(self.attach_avatars([Video.from_dict(d) for d in raw["items"]]), raw.get("next", ""), raw.get("total"))

    def my_playlists(self, page_token: str = "") -> Page[Playlist]:
        def fetch():
            data = self.api.call("playlists.list", {"part": "snippet,contentDetails,status", "mine": "true",
                                                    "maxResults": 50, "pageToken": page_token or None}, auth="required")
            return {"items": [Playlist.from_api(i).to_dict() for i in data.get("items", [])],
                    "next": data.get("nextPageToken", ""), "total": (data.get("pageInfo") or {}).get("totalResults")}

        raw = self._cached(f"mine:playlists:{page_token}", 600, fetch)
        return Page([Playlist.from_dict(d) for d in raw["items"]], raw.get("next", ""), raw.get("total"))

    def create_playlist(self, title: str, description: str = "", privacy: str = "private") -> Playlist:
        data = self.api.call("playlists.insert", {"part": "snippet,status"}, body={
            "snippet": {"title": title, "description": description}, "status": {"privacyStatus": privacy}},
            auth="required")
        self.cache.delete_prefix("mine:playlists:")
        return Playlist.from_api(data)

    def add_to_playlist(self, playlist_id: str, video_id: str) -> str:
        data = self.api.call("playlistItems.insert", {"part": "snippet"}, body={
            "snippet": {"playlistId": playlist_id, "resourceId": {"kind": "youtube#video", "videoId": video_id}}},
            auth="required")
        self.cache.delete_prefix(f"mine:plitems:{playlist_id}:")
        self.cache.delete_prefix("mine:playlists:")
        return data.get("id", "")

    def remove_from_playlist(self, playlist_id: str, video_id: str, item_id: str = "") -> None:
        if not item_id:
            data = self.api.call("playlistItems.list", {"part": "id", "playlistId": playlist_id, "videoId": video_id},
                                 auth="required")
            items = data.get("items") or []
            if not items:
                return
            item_id = items[0].get("id", "")
        self.api.call("playlistItems.delete", {"id": item_id}, auth="required")
        self.cache.delete_prefix(f"mine:plitems:{playlist_id}:")
        self.cache.delete_prefix("mine:playlists:")

    # ------------------------------------------------------------------ setup helpers
    def test_api_key(self, key: str) -> None:
        """Validate a key with a 1-unit request. Raises on failure."""
        probe = YouTubeApi(self.http, lambda: key, None, self.api.quota, self.api.base_url)
        probe.call("videoCategories.list", {"part": "snippet", "regionCode": self.region}, auth="key")

    def require_account(self) -> None:
        if not (self.api.tokens and self.api.tokens.is_signed_in()):
            raise AuthRequiredError()
