import threading
import time

import pytest

from novatube.database.db import Database
from novatube.database.repository import Repositories
from novatube.services.http import NetworkError
from novatube.services.youtube.api import QuotaTracker, YouTubeApi
from novatube.services.youtube.errors import AuthRequiredError, NotConfiguredError, QuotaExceededError
from novatube.services.youtube.service import YouTubeService


def video_item(vid, duration="PT4M27S"):
    return {
        "id": vid,
        "snippet": {"title": f"Title {vid}", "channelId": "UCabc", "channelTitle": "Chan",
                    "publishedAt": "2026-12-01T10:00:00Z", "thumbnails": {"medium": {"url": "m"}, "maxres": {"url": "x"}}},
        "contentDetails": {"duration": duration, "definition": "hd"},
        "statistics": {"viewCount": "487000", "likeCount": "52000"},
        "status": {"embeddable": True},
    }


def build(router, key="KEY"):
    from tests.conftest import FakeHttp

    db = Database(":memory:")
    repos = Repositories(db)
    http = FakeHttp(router)
    quota = QuotaTracker(repos.quota)
    api = YouTubeApi(http, lambda: key, None, quota, base_url="https://api.test/youtube/v3")
    return YouTubeService(api, repos.api_cache, http, None), http, repos


def test_videos_are_batched_cached_and_quota_counted(qapp):
    from tests.conftest import FakeResponse

    def router(method, url, kw):
        if url.endswith("/videos"):
            ids = kw["params"]["id"].split(",")
            assert kw["params"]["key"] == "KEY"
            return FakeResponse(200, {"items": [video_item(i) for i in ids]})
        if url.endswith("/channels"):
            return FakeResponse(200, {"items": [{"id": "UCabc", "snippet": {"title": "Chan", "thumbnails": {"default": {"url": "https://yt3.ggpht.com/a=s88-c"}}}}]})
        raise AssertionError(url)

    service, http, repos = build(router)
    vids = service.videos([f"id{i}" for i in range(60)])
    assert len(vids) == 60 and vids[0].duration == 267 and vids[0].view_count == 487000
    calls = [c for c in http.calls if c[1].endswith("/videos")]
    assert len(calls) == 2  # 50 + 10
    service.videos(["id1", "id2"])
    assert len([c for c in http.calls if c[1].endswith("/videos")]) == 2  # served from cache
    assert service.quota_used_today() == 2
    video = service.video("id3")
    assert video.channel_avatar.endswith("=s88-c")


def test_search_costs_100_and_dedups_concurrent_calls(qapp):
    from tests.conftest import FakeResponse

    gate = threading.Event()
    search_calls = []

    def router(method, url, kw):
        if url.endswith("/search"):
            search_calls.append(1)
            gate.wait(2)
            return FakeResponse(200, {"items": [{"id": {"kind": "youtube#video", "videoId": "v1"},
                                                 "snippet": {"title": "It&#39;s here", "channelId": "UCabc"}}],
                                      "pageInfo": {"totalResults": 1}})
        if url.endswith("/videos"):
            return FakeResponse(200, {"items": [video_item("v1")]})
        if url.endswith("/channels"):
            return FakeResponse(200, {"items": []})
        raise AssertionError(url)

    service, _http, _repos = build(router)
    results = []
    threads = [threading.Thread(target=lambda: results.append(service.search("minecraft"))) for _ in range(4)]
    for t in threads:
        t.start()
    time.sleep(0.2)
    gate.set()
    for t in threads:
        t.join()
    assert len(search_calls) == 1
    assert results[0].items[0].video.title == "Title v1"  # enriched from videos.list
    assert service.quota_used_today() >= 101


def test_stale_cache_served_on_network_failure(qapp):
    from tests.conftest import FakeResponse

    state = {"online": True}

    def router(method, url, kw):
        if not state["online"]:
            raise NetworkError("offline")
        if url.endswith("/videos"):
            return FakeResponse(200, {"items": [video_item("t1")]})
        if url.endswith("/channels"):
            return FakeResponse(200, {"items": []})
        raise AssertionError(url)

    service, _http, repos = build(router)
    page = service.trending()
    assert page.items[0].id == "t1"
    # expire everything, go offline
    repos.db.execute("UPDATE api_cache SET expires_at = 0")
    state["online"] = False
    stale = []
    service.events.stale.connect(lambda reason: stale.append(reason))
    page = service.trending()
    assert page.items[0].id == "t1"
    assert stale == ["offline"]


def test_error_mapping(qapp):
    from tests.conftest import FakeResponse

    def router(method, url, kw):
        return FakeResponse(403, {"error": {"code": 403, "message": "quota", "errors": [{"reason": "quotaExceeded"}]}})

    service, _http, _repos = build(router)
    with pytest.raises(QuotaExceededError):
        service.trending()
    service_no_key, _h, _r = build(router, key="")
    with pytest.raises(NotConfiguredError):
        service_no_key.trending()
    with pytest.raises(AuthRequiredError):
        service.liked_videos()


def test_rss_parsing():
    from novatube.services.youtube.rss import parse_feed

    xml = b"""<?xml version="1.0"?><feed xmlns:yt="http://www.youtube.com/xml/schemas/2015"
      xmlns:media="http://search.yahoo.com/mrss/" xmlns="http://www.w3.org/2005/Atom">
      <yt:channelId>UCabc</yt:channelId><title>Chan</title><author><name>Chan</name></author>
      <entry><yt:videoId>vid00000001</yt:videoId><yt:channelId>UCabc</yt:channelId><title>New upload</title>
       <link rel="alternate" href="https://www.youtube.com/shorts/vid00000001"/>
       <author><name>Chan</name></author><published>2026-12-19T10:00:00+00:00</published>
       <media:group><media:thumbnail url="https://i.ytimg.com/vi/vid00000001/hqdefault.jpg"/>
       <media:description>Desc</media:description><media:community><media:starRating count="12"/>
       <media:statistics views="3456"/></media:community></media:group></entry></feed>"""
    videos = parse_feed(xml)
    assert videos[0].id == "vid00000001" and videos[0].view_count == 3456 and videos[0].short
    assert videos[0].channel_title == "Chan"
