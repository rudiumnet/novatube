"""NovaTube's own 'For You' feed.

The YouTube Data API offers no personalised home feed (and retired related-video search in
2023), so recommendations are assembled locally from four sources the user controls:

* subscriptions — newest uploads of subscribed/followed channels (RSS, no quota)
* history       — channels you watch most but don't follow (RSS, no quota)
* trending      — most-popular chart for your region and chosen categories (1 unit each)
* interests     — keyword searches you configure (100 units each, cached 12 h)

Candidates are scored on freshness, popularity and channel affinity, weighted per source,
then diversified so a single channel can't flood the grid.
"""
from __future__ import annotations

import logging
import math
import random
import threading
import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date

from novatube.app.settings import Settings
from novatube.services.http import NetworkError
from novatube.services.library import LibraryService
from novatube.services.youtube import parsing
from novatube.services.youtube.errors import QuotaExceededError, YouTubeError
from novatube.services.youtube.models import Video
from novatube.services.youtube.service import YouTubeService

log = logging.getLogger(__name__)

SOURCES = ("subscriptions", "history", "trending", "interests")


@dataclass
class FeedResult:
    videos: list[Video]
    featured: list[Video]
    notes: list[str] = field(default_factory=list)
    built_at: float = field(default_factory=time.time)
    source_counts: dict[str, int] = field(default_factory=dict)


class RecommendationEngine:
    def __init__(self, youtube: YouTubeService, library: LibraryService, settings: Settings, account=None):
        self.youtube = youtube
        self.library = library
        self.settings = settings
        self.account = account
        self._lock = threading.Lock()
        self._cached: FeedResult | None = None
        self._signature: tuple = ()

    # ------------------------------------------------------------------ inputs
    def weights(self) -> dict[str, float]:
        return {s: float(self.settings.get(f"feed.weight.{s}", 0.0) or 0.0) for s in SOURCES}

    def subscription_channels(self) -> list[tuple[str, str, str]]:
        """(channel_id, title, avatar) for local follows plus YouTube subscriptions when signed in."""
        channels: dict[str, tuple[str, str, str]] = {}
        for follow in self.library.follows():
            channels[follow.channel_id] = (follow.channel_id, follow.title, follow.avatar)
        if self.account is not None and self.account.is_signed_in() and not self.youtube.demo:
            try:
                for ch in self.youtube.all_subscriptions():
                    channels.setdefault(ch.id, (ch.id, ch.title, ch.avatar(88)))
            except (YouTubeError, NetworkError) as exc:
                log.info("Subscriptions unavailable for feed: %s", exc)
        if self.youtube.demo and not channels:
            from novatube.services.youtube.demo import CHANNEL
            channels[CHANNEL["id"]] = (CHANNEL["id"], CHANNEL["title"], "")
        return list(channels.values())

    def _signature_now(self) -> tuple:
        keys = ("feed.interests", "feed.categories", "feed.hide_watched", "feed.hide_shorts", "feed.interest_searches")
        return tuple(str(self.settings.get(k)) for k in keys) + tuple(self.weights().values())

    def invalidate(self) -> None:
        with self._lock:
            self._cached = None

    # ------------------------------------------------------------------ build
    def build(self, force: bool = False) -> FeedResult:
        signature = self._signature_now()
        with self._lock:
            cached = self._cached
        if not force and cached and cached.built_at > time.time() - 600 and signature == self._signature:
            return cached

        weights = self.weights()
        notes: list[str] = []
        affinity = self.library.repos.history.channel_affinity()

        subs = [cid for cid, _t, _a in self.subscription_channels()]
        subs.sort(key=lambda c: -affinity.get(c, 0))
        sub_videos = self.youtube.feeds(subs[:18], per_channel=4) if weights["subscriptions"] > 0 and subs else []

        sub_set = set(subs)
        history_channels = [cid for cid, _t, _n in self.library.repos.history.top_channels(45, 14) if cid not in sub_set][:8]
        history_videos = self.youtube.feeds(history_channels, per_channel=3) if weights["history"] > 0 else []

        trending: list[Video] = []
        failures: list[BaseException] = []
        if weights["trending"] > 0 or not (sub_videos or history_videos):
            try:
                trending.extend(self.youtube.trending(max_results=20).items)
            except (YouTubeError, NetworkError) as exc:
                failures.append(exc)
            for category in (self.settings.get("feed.categories") or [])[:3]:
                try:
                    trending.extend(self.youtube.trending(str(category), max_results=12).items)
                except (YouTubeError, NetworkError) as exc:
                    log.info("Trending for category %s unavailable: %s", category, exc)

        interest_videos = self._interest_videos(weights, notes)

        candidates: dict[str, Video] = {}
        hidden_v, hidden_c = self.library.hidden_video_ids(), self.library.hidden_channel_ids()
        multi_source: defaultdict[str, int] = defaultdict(int)
        for source, videos in (("subscriptions", sub_videos), ("history", history_videos),
                               ("trending", trending), ("interests", interest_videos)):
            for video in videos:
                if not video.id or video.id in hidden_v or video.channel_id in hidden_c:
                    continue
                multi_source[video.id] += 1
                if video.id not in candidates:
                    video.source = source
                    candidates[video.id] = video

        if not candidates and failures:
            raise failures[0]

        # Fill durations/statistics for RSS-only entries (1 quota unit per 50 videos), newest first.
        light = sorted((v for v in candidates.values() if not v.detailed),
                       key=lambda v: parsing.timestamp(v.published_at), reverse=True)[:100]
        if light:
            for video in self.youtube.enrich(light):
                candidates[video.id] = video
        self.youtube.attach_avatars(list(candidates.values()))

        ranked = self._score(list(candidates.values()), weights, affinity, multi_source)
        featured = self._featured(trending, ranked)
        counts: dict[str, int] = defaultdict(int)
        for video in ranked:
            counts[video.source] += 1
        result = FeedResult(ranked, featured, notes, time.time(), dict(counts))
        with self._lock:
            self._cached = result
            self._signature = signature
        return result

    def _interest_videos(self, weights: dict[str, float], notes: list[str]) -> list[Video]:
        interests = [s.strip() for s in (self.settings.get("feed.interests") or []) if str(s).strip()]
        budget = int(self.settings.get("feed.interest_searches", 2) or 0)
        if weights["interests"] <= 0 or not interests or budget <= 0:
            return []
        today = date.today()
        offset = today.toordinal() % len(interests)
        picked = (interests[offset:] + interests[:offset])[:budget]
        published_after = parsing.rfc3339_days_ago(60)[:10] + "T00:00:00Z"  # stable for the whole day
        videos: list[Video] = []
        for query in picked:
            key = f"interest:{query.lower()}:{today.isoformat()}"

            def fetch(q=query):
                page = self.youtube.search(q, kind="video", published_after=published_after, max_results=12)
                return [i.video.to_dict() for i in page.items if i.video]

            try:
                videos.extend(Video.from_dict(d) for d in self.youtube._cached(key, 12 * 3600, fetch))
            except QuotaExceededError:
                notes.append("Interest searches paused: daily quota reached.")
                break
            except (YouTubeError, NetworkError) as exc:
                log.info("Interest search '%s' failed: %s", query, exc)
        return videos

    def _score(self, videos: list[Video], weights: dict[str, float], affinity: dict[str, int],
               multi_source: dict[str, int]) -> list[Video]:
        hide_watched = bool(self.settings.get("feed.hide_watched"))
        hide_shorts = bool(self.settings.get("feed.hide_shorts"))
        progress = self.library.repos.history.positions([v.id for v in videos])
        now = time.time()
        rng = random.Random(int(now // 900))  # stable for 15 minutes, varies between refreshes
        scored: list[tuple[float, Video]] = []
        for video in videos:
            if hide_shorts and video.is_short:
                continue
            published = parsing.timestamp(video.published_at)
            age_days = max(0.0, (now - published) / 86400) if published else 30.0
            freshness = math.exp(-age_days / 10.0)
            popularity = min(1.0, math.log10((video.view_count or 0) + 10) / 7.0)
            channel_affinity = min(1.0, affinity.get(video.channel_id, 0) / 6.0)
            score = max(weights.get(video.source, 0.5), 0.05) * (0.45 * freshness + 0.25 * popularity + 0.30 * channel_affinity)
            score *= 1.0 + 0.15 * (multi_source.get(video.id, 1) - 1)
            score += rng.uniform(0, 0.04)
            if video.is_short:
                score *= 0.7
            if video.is_upcoming:
                score *= 0.6
            seen = progress.get(video.id)
            if seen:
                position, duration, completed = seen
                if completed or (duration and position > duration * 0.9):
                    if hide_watched:
                        continue
                    score *= 0.35
                else:
                    score *= 0.85
            scored.append((score, video))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return diversify([v for _s, v in scored])

    @staticmethod
    def _featured(trending: list[Video], ranked: list[Video], count: int = 5) -> list[Video]:
        pool = [v for v in trending if v.thumbnails.get("maxres") or v.thumbnails.get("standard")]
        pool += [v for v in ranked if v not in pool and not v.is_short]
        featured, channels = [], set()
        for video in pool:
            if video.channel_id in channels:
                continue
            featured.append(video)
            channels.add(video.channel_id)
            if len(featured) >= count:
                break
        return featured


def diversify(videos: list[Video], per_channel: int = 2, window: int = 12) -> list[Video]:
    result: list[Video] = []
    deferred: list[Video] = []
    for video in videos:
        start = (len(result) // window) * window
        if sum(1 for v in result[start:] if v.channel_id == video.channel_id) >= per_channel:
            deferred.append(video)
            continue
        result.append(video)
    return result + deferred
