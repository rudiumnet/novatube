import threading

from novatube.database.db import Database
from novatube.database.repository import Repositories


def make():
    db = Database(":memory:")
    return db, Repositories(db)


def test_migrations_and_watch_later():
    db, repos = make()
    assert db.schema_version == 1
    wl = repos.playlists.watch_later_id()
    assert repos.playlists.get(wl).is_watch_later
    assert repos.playlists.watch_later_id() == wl


def test_history_progress_and_affinity():
    _db, repos = make()
    video = {"id": "v1", "title": "Video", "channel_id": "UC1", "channel_title": "Chan", "duration": 600}
    repos.history.record_view(video, "thumb")
    repos.history.record_view(video, "thumb")
    repos.history.update_progress("v1", 120, 600, False)
    entry = repos.history.get("v1")
    assert entry.watch_count == 2 and entry.position == 120 and not entry.completed
    assert repos.history.continue_watching()[0].video_id == "v1"
    assert repos.history.top_channels()[0][0] == "UC1"
    repos.history.update_progress("v1", 590, 600, True)
    assert repos.history.get("v1").completed
    assert repos.history.continue_watching() == []


def test_playlist_ordering():
    _db, repos = make()
    pid = repos.playlists.create("Mix")
    for i in range(4):
        assert repos.playlists.add_item(pid, {"id": f"v{i}", "thumbnails": {"medium": f"t{i}"}})
    assert not repos.playlists.add_item(pid, {"id": "v1"})
    repos.playlists.move_item(pid, "v3", 0)
    assert [e.video_id for e in repos.playlists.items(pid)] == ["v3", "v0", "v1", "v2"]
    repos.playlists.remove_item(pid, "v0")
    assert [e.position for e in repos.playlists.items(pid)] == [0, 1, 2]
    pl = repos.playlists.get(pid)
    assert pl.item_count == 3 and pl.thumbnails[0] == "t3"


def test_cache_and_threads():
    db, repos = make()
    repos.api_cache.set("k", {"a": 1}, ttl=60)
    results = []

    def worker():
        results.append(repos.api_cache.get("k")[0])

    threads = [threading.Thread(target=worker) for _ in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results == [{"a": 1}] * 5
    repos.api_cache.delete_prefix("k")
    assert repos.api_cache.get("k") is None


def test_notifications_dedupe():
    _db, repos = make()
    assert repos.notifications.add("upload", "t", video_id="v1")
    assert not repos.notifications.add("upload", "t", video_id="v1")
    assert repos.notifications.unread_count() == 1
    repos.notifications.mark_all_read()
    assert repos.notifications.unread_count() == 0
