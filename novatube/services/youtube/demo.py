"""Offline demo backend (``--demo``): fixture data shaped like real API responses.

The videos are Blender Foundation open movies that are published on YouTube, so playback
works through the normal embedded player. Metadata here is illustrative demo data; nothing
is fetched from the YouTube Data API in this mode and no quota is used.
"""
from __future__ import annotations

from typing import Any

from novatube.database.db import Database
from novatube.database.repository import ApiCacheRepository
from novatube.services.http import HttpClient
from novatube.services.youtube.api import QuotaTracker
from novatube.services.youtube.errors import AuthRequiredError, NotFoundError
from novatube.services.youtube.models import Video
from novatube.services.youtube.service import ServiceEvents, YouTubeService

CHANNEL_ID = "UCSMOQeBJ2RAnuFungnQOxLg"
CHANNEL = {
    "id": CHANNEL_ID, "title": "Blender (demo)", "handle": "@BlenderOfficial",
    "description": (
        "Demo data shown by NovaTube's offline demo mode. Blender is the free and open source 3D creation "
        "suite; these open movies are published on YouTube by the Blender Foundation.\n\n"
        "https://www.blender.org\nhttps://studio.blender.org\nhttps://github.com/blender"
    ),
    "published_at": "2006-03-09T00:00:00Z", "country": "NL",
}

_DESCRIPTION = (
    "Demo entry — description text is illustrative.\n\n"
    "An open movie made with Blender by the Blender Studio. Learn more at https://studio.blender.org "
    "#blender #openmovie #animation"
)

# id, title, duration (s), published, category, tags, chapters (illustrative)
FIXTURE: list[tuple[str, str, int, str, str, list[str], str]] = [
    ("aqz-KE-bpKQ", "Big Buck Bunny 60fps 4K - Official Blender Foundation Short Film", 635, "2014-11-10T14:05:55Z", "1",
     ["blender", "short film", "animation"],
     "0:00 Opening\n1:10 A quiet morning\n3:05 The three bullies\n5:20 Bunny prepares\n8:05 Payback\n9:40 Credits"),
    ("eRsGyueVLvQ", "Sintel - Open Movie by Blender Foundation", 888, "2010-09-30T16:00:00Z", "1",
     ["sintel", "fantasy", "blender"], ""),
    ("R6MlUcmOul8", "Tears of Steel - Blender VFX Open Movie", 734, "2012-09-26T12:00:00Z", "1",
     ["vfx", "sci-fi", "blender"], ""),
    ("WhWc3b3KhnY", "Spring - Blender Open Movie", 464, "2019-04-04T13:00:00Z", "1",
     ["spring", "eevee", "blender"], ""),
    ("Y-rmzh0PI3c", "Cosmos Laundromat - First Cycle. Official Blender Foundation release.", 730, "2015-08-10T15:00:00Z", "1",
     ["cosmos laundromat", "blender"], ""),
    ("_cMxraX_5RE", "Sprite Fright - Blender Open Movie", 629, "2021-10-29T15:00:00Z", "1",
     ["sprite fright", "comedy", "blender"], ""),
    ("mN0zPOpADL4", "Agent 327: Operation Barbershop", 231, "2017-05-15T12:00:00Z", "1",
     ["agent 327", "action", "blender"], ""),
    ("PVGeM40dABA", "Coffee Run - Blender Open Movie", 184, "2020-05-29T15:00:00Z", "1",
     ["coffee run", "eevee", "blender"], ""),
]


def _video_item(entry) -> dict[str, Any]:
    vid, title, duration, published, category, tags, chapters = entry
    description = (chapters + "\n\n" if chapters else "") + _DESCRIPTION
    m, s = divmod(duration, 60)
    return {
        "kind": "youtube#video", "id": vid,
        "snippet": {
            "publishedAt": published, "channelId": CHANNEL_ID, "title": title, "description": description,
            "channelTitle": CHANNEL["title"], "tags": tags, "categoryId": category, "liveBroadcastContent": "none",
            "thumbnails": {
                "default": {"url": f"https://i.ytimg.com/vi/{vid}/default.jpg"},
                "medium": {"url": f"https://i.ytimg.com/vi/{vid}/mqdefault.jpg"},
                "high": {"url": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"},
                "maxres": {"url": f"https://i.ytimg.com/vi/{vid}/maxresdefault.jpg"},
            },
        },
        "contentDetails": {"duration": f"PT{m}M{s}S", "definition": "hd", "caption": "false"},
        "statistics": {},
        "status": {"embeddable": True, "license": "creativeCommon", "madeForKids": False},
    }


def _search_item(entry) -> dict[str, Any]:
    full = _video_item(entry)
    return {"kind": "youtube#searchResult", "id": {"kind": "youtube#video", "videoId": full["id"]},
            "snippet": full["snippet"]}


def _channel_item() -> dict[str, Any]:
    return {
        "kind": "youtube#channel", "id": CHANNEL_ID,
        "snippet": {"title": CHANNEL["title"], "description": CHANNEL["description"], "customUrl": CHANNEL["handle"],
                    "publishedAt": CHANNEL["published_at"], "country": CHANNEL["country"], "thumbnails": {}},
        "statistics": {"hiddenSubscriberCount": False, "videoCount": str(len(FIXTURE))},
        "contentDetails": {"relatedPlaylists": {"uploads": "UU" + CHANNEL_ID[2:]}},
        "brandingSettings": {"channel": {"unsubscribedTrailer": "aqz-KE-bpKQ"}, "image": {}},
    }


class DemoApi:
    """Answers the subset of API operations NovaTube uses, from fixtures."""

    def __init__(self, quota: QuotaTracker):
        self.quota = quota
        self.tokens = None
        self.base_url = "demo://"

    def has_credentials(self) -> bool:
        return True

    def call(self, op: str, params: dict[str, Any] | None = None, *, body=None, auth: str = "auto") -> dict[str, Any]:
        params = params or {}
        if auth == "required" or params.get("mine") or params.get("myRating"):
            raise AuthRequiredError("Google sign-in isn't available in demo mode.")
        if op == "videos.list":
            ids = params.get("id")
            entries = FIXTURE if not ids else [e for e in FIXTURE if e[0] in str(ids).split(",")]
            return {"items": [_video_item(e) for e in entries], "pageInfo": {"totalResults": len(entries)}}
        if op == "search.list":
            q = str(params.get("q") or "").lower()
            words = [w for w in q.split() if len(w) > 2]
            entries = [e for e in FIXTURE if not words or any(w in (e[1] + " " + " ".join(e[5])).lower() for w in words)]
            items = [_search_item(e) for e in (entries or FIXTURE)]
            if "channel" in str(params.get("type", "")):
                items.insert(0, {"kind": "youtube#searchResult", "id": {"kind": "youtube#channel", "channelId": CHANNEL_ID},
                                 "snippet": _channel_item()["snippet"] | {"channelId": CHANNEL_ID}})
            return {"items": items, "pageInfo": {"totalResults": len(items)}}
        if op == "channels.list":
            ids = str(params.get("id") or CHANNEL_ID)
            return {"items": [_channel_item()] if CHANNEL_ID in ids or params.get("forHandle") else []}
        if op == "playlistItems.list":
            pid = str(params.get("playlistId", ""))
            if pid.startswith("UUSH"):
                raise NotFoundError("No shorts", reason="playlistNotFound", status=404)
            entries = FIXTURE[:5] if pid == "PLDEMO1" else FIXTURE
            return {"items": [{"id": f"item-{e[0]}", "snippet": _video_item(e)["snippet"] | {
                "resourceId": {"videoId": e[0]}, "videoOwnerChannelId": CHANNEL_ID,
                "videoOwnerChannelTitle": CHANNEL["title"]}, "contentDetails": {"videoId": e[0]},
                "status": {"privacyStatus": "public"}} for e in entries]}
        if op == "playlists.list":
            item = {"id": "PLDEMO1", "snippet": {"title": "Open Movies (demo playlist)", "channelId": CHANNEL_ID,
                                                 "channelTitle": CHANNEL["title"], "description": "Demo playlist",
                                                 "thumbnails": _video_item(FIXTURE[0])["snippet"]["thumbnails"]},
                    "contentDetails": {"itemCount": 5}}
            return {"items": [item]}
        if op == "channelSections.list":
            return {"items": [
                {"id": "s1", "snippet": {"type": "recentUploads", "position": 0}},
                {"id": "s2", "snippet": {"type": "singlePlaylist", "position": 1, "title": "Open Movies"},
                 "contentDetails": {"playlists": ["PLDEMO1"]}},
            ]}
        if op == "videoCategories.list":
            names = {"1": "Film & Animation", "10": "Music", "17": "Sports", "20": "Gaming", "22": "People & Blogs",
                     "24": "Entertainment", "27": "Education", "28": "Science & Technology"}
            return {"items": [{"id": k, "snippet": {"title": v, "assignable": True}} for k, v in names.items()]}
        return {"items": []}


class DemoYouTubeService(YouTubeService):
    demo = True

    def __init__(self, http: HttpClient, settings=None, events: ServiceEvents | None = None):
        self._demo_db = Database(":memory:")
        super().__init__(DemoApi(QuotaTracker(None)), ApiCacheRepository(self._demo_db), http, settings, events)  # type: ignore[arg-type]

    def channel_feed(self, channel_id: str) -> list[Video]:
        if channel_id != CHANNEL_ID:
            return []
        return [Video.from_api(_video_item(e)) for e in FIXTURE]

    def suggestions(self, query: str) -> list[str]:
        q = query.lower().strip()
        titles = [e[1] for e in FIXTURE]
        return [t for t in titles if q and q in t.lower()][:8]

    def test_api_key(self, key: str) -> None:
        return None
