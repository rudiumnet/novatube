from datetime import datetime, timezone

from novatube.services.youtube import parsing


def test_iso_durations():
    assert parsing.parse_iso_duration("PT4M27S") == 267
    assert parsing.parse_iso_duration("PT1H2M3S") == 3723
    assert parsing.parse_iso_duration("P1DT2H") == 93600
    assert parsing.parse_iso_duration("P0D") == 0
    assert parsing.parse_iso_duration("garbage") is None
    assert parsing.format_duration(267) == "4:27"
    assert parsing.format_duration(3723) == "1:02:03"
    assert parsing.format_duration(None) == ""


def test_counts():
    assert parsing.format_count(893) == "893"
    assert parsing.format_count(1200) == "1.2K"
    assert parsing.format_count(487_000) == "487K"
    assert parsing.format_count(1_203_415) == "1.2M"
    assert parsing.format_count(12_500_000) == "12M"
    assert parsing.format_views(1) == "1 view"
    assert parsing.format_views(52_000) == "52K views"
    assert parsing.format_subscribers(112_000) == "112K subscribers"


def test_relative_time():
    now = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
    assert parsing.relative_time("2026-12-14T12:00:00Z", now) == "6 days ago"
    assert parsing.relative_time("2026-11-29T12:00:00Z", now) == "3 weeks ago"
    assert parsing.relative_time("2026-12-20T11:59:30Z", now) == "just now"
    assert parsing.relative_time("2024-12-01T00:00:00Z", now) == "2 years ago"


def test_chapters_follow_youtube_rules():
    text = "Intro text\n0:00 Intro\n2:14 Planning\n6:37 - Foundation\n12:03 Building\n18:40 Decorating\n22:56 Final Result\n"
    chapters = parsing.parse_chapters(text, duration=1459)
    assert [c.title for c in chapters] == ["Intro", "Planning", "Foundation", "Building", "Decorating", "Final Result"]
    assert chapters[1].start == 134 and chapters[1].end == 397
    assert chapters[-1].end == 1459
    assert parsing.chapter_at(chapters, 400) == 2
    # must start at 0:00
    assert parsing.parse_chapters("1:00 a\n2:00 b\n3:00 c", 400) == []
    # fewer than three chapters
    assert parsing.parse_chapters("0:00 a\n2:00 b", 400) == []
    # chapters shorter than 10 seconds are rejected
    assert parsing.parse_chapters("0:00 a\n0:05 b\n1:00 c", 400) == []


def test_youtube_urls():
    assert parsing.parse_youtube_url("https://www.youtube.com/watch?v=aqz-KE-bpKQ&t=90") == ("video", "aqz-KE-bpKQ", 90)
    assert parsing.parse_youtube_url("https://youtu.be/aqz-KE-bpKQ?t=1m5s") == ("video", "aqz-KE-bpKQ", 65)
    assert parsing.parse_youtube_url("https://youtube.com/shorts/aqz-KE-bpKQ")[0] == "video"
    assert parsing.parse_youtube_url("https://www.youtube.com/@RudyG111") == ("handle", "@RudyG111", 0)
    assert parsing.parse_youtube_url("https://www.youtube.com/playlist?list=PL123") == ("playlist", "PL123", 0)
    assert parsing.parse_youtube_url("https://example.com/watch?v=aqz-KE-bpKQ") is None


def test_description_html_links():
    out = parsing.description_html("See https://x.com/nova and #minecraft at 4:27 <b>", "#f00")
    assert 'href="https://x.com/nova"' in out
    assert 'href="nova://hashtag/minecraft"' in out
    assert 'href="nova://seek/267"' in out
    assert "&lt;b&gt;" in out


def test_extract_links_and_keywords():
    links = parsing.extract_links("Follow me https://twitter.com/rudy and https://github.com/rudy/project.")
    assert ("X / Twitter", "https://twitter.com/rudy") in links
    assert links[1] == ("GitHub", "https://github.com/rudy/project")
    assert parsing.keywords_from_title("I Built a Massive Castle in Minecraft Survival!", ["minecraft"]).startswith("minecraft")
    assert parsing.resize_ggpht("https://yt3.ggpht.com/abc=s88-c-k-c0x00ffffff-no-rj", 176).endswith("=s176-c-k-c0x00ffffff-no-rj")
