"""Public channel RSS feeds: the newest ~15 uploads per channel without using API quota."""
from __future__ import annotations

import xml.etree.ElementTree as ET

from novatube.services.youtube.models import Video

FEED_URL = "https://www.youtube.com/feeds/videos.xml"
NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "yt": "http://www.youtube.com/xml/schemas/2015",
    "media": "http://search.yahoo.com/mrss/",
}


def parse_feed(data: bytes | str) -> list[Video]:
    root = ET.fromstring(data)
    channel_id = root.findtext("yt:channelId", default="", namespaces=NS)
    if channel_id and not channel_id.startswith("UC"):
        channel_id = "UC" + channel_id
    channel_title = root.findtext("atom:author/atom:name", default="", namespaces=NS) or root.findtext(
        "atom:title", default="", namespaces=NS
    )
    videos: list[Video] = []
    for entry in root.findall("atom:entry", NS):
        vid = entry.findtext("yt:videoId", default="", namespaces=NS)
        if not vid:
            continue
        link = entry.find("atom:link", NS)
        href = link.get("href", "") if link is not None else ""
        group = entry.find("media:group", NS)
        description, thumb, views, likes = "", "", None, None
        if group is not None:
            description = group.findtext("media:description", default="", namespaces=NS)
            thumb_el = group.find("media:thumbnail", NS)
            if thumb_el is not None:
                thumb = thumb_el.get("url", "")
            community = group.find("media:community", NS)
            if community is not None:
                stats = community.find("media:statistics", NS)
                stars = community.find("media:starRating", NS)
                views = _int(stats.get("views")) if stats is not None else None
                likes = _int(stars.get("count")) if stars is not None else None
        thumbs = {"medium": f"https://i.ytimg.com/vi/{vid}/mqdefault.jpg"}
        if thumb:
            thumbs["high"] = thumb
        videos.append(Video(
            id=vid,
            title=entry.findtext("atom:title", default="", namespaces=NS),
            channel_id=entry.findtext("yt:channelId", default="", namespaces=NS) or channel_id,
            channel_title=entry.findtext("atom:author/atom:name", default="", namespaces=NS) or channel_title,
            description=description,
            published_at=entry.findtext("atom:published", default="", namespaces=NS),
            view_count=views,
            like_count=likes,
            thumbnails=thumbs,
            short="/shorts/" in href,
        ))
    return videos


def _int(value) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
