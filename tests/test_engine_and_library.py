from novatube.app.settings import Settings
from novatube.database.db import Database
from novatube.database.repository import Repositories
from novatube.services.http import HttpClient
from novatube.services.library import LibraryService
from novatube.services.recommendations.engine import RecommendationEngine, diversify
from novatube.services.youtube.demo import DemoYouTubeService
from novatube.services.youtube.models import Video


def make(qapp):
    db = Database(":memory:")
    repos = Repositories(db)
    settings = Settings(repos.settings)
    library = LibraryService(repos, settings)
    youtube = DemoYouTubeService(HttpClient(), settings)
    return settings, library, youtube


def test_feed_builds_scores_and_respects_hidden(qapp):
    settings, library, youtube = make(qapp)
    engine = RecommendationEngine(youtube, library, settings)
    result = engine.build(force=True)
    assert result.videos, "demo feed should not be empty"
    assert result.featured
    hidden = result.videos[0]
    library.hide_video(hidden)
    again = engine.build(force=True)
    assert hidden.id not in {v.id for v in again.videos}
    library.hide_channel(hidden.channel_id)
    assert engine.build(force=True).videos == []


def test_hide_watched_and_shorts(qapp):
    settings, library, youtube = make(qapp)
    engine = RecommendationEngine(youtube, library, settings)
    first = engine.build(force=True).videos[0]
    library.record_view(first)
    library.save_progress(first.id, (first.duration or 600) * 0.95, first.duration)
    settings.set("feed.hide_watched", True)
    assert first.id not in {v.id for v in engine.build(force=True).videos}


def test_diversify_limits_channel_runs():
    videos = [Video(id=f"a{i}", channel_id="A") for i in range(5)] + [Video(id=f"b{i}", channel_id="B") for i in range(2)]
    ordered = diversify(videos, per_channel=2, window=4)
    first_window = ordered[:4]
    assert sum(1 for v in first_window if v.channel_id == "A") <= 2
    assert {v.id for v in ordered} == {v.id for v in videos}


def test_library_export_import_roundtrip(qapp):
    settings, library, _youtube = make(qapp)
    video = Video(id="vid00000001", title="Hello", channel_id="UC1", channel_title="Chan", duration=300)
    pid = library.create_playlist("Mix")
    library.add_to_playlist(pid, video)
    library.toggle_watch_later(video)
    library.record_view(video)
    library.add_search("synthwave")
    data = library.export_data()

    _s2, other, _y2 = make(qapp)
    message = other.import_data(data)
    assert "Imported 1 playlists" in message
    assert other.in_watch_later(video.id)
    assert [v.id for v in other.playlist_videos(other.playlists(include_watch_later=False)[0].id)] == [video.id]
    assert other.history(10)[0].video_id == video.id
    assert other.search_history() == ["synthwave"]


def test_resume_position_rules(qapp):
    _settings, library, _youtube = make(qapp)
    video = Video(id="vid00000002", title="Long", duration=1200)
    library.record_view(video)
    library.save_progress(video.id, 10, 1200)
    assert library.resume_position(video.id) == 0.0  # too early to bother resuming
    library.save_progress(video.id, 400, 1200)
    assert library.resume_position(video.id) == 400.0
    library.save_progress(video.id, 1150, 1200)
    assert library.resume_position(video.id) == 0.0  # finished
