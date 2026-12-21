"""Initial schema."""

SQL = """
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS watch_history (
    video_id      TEXT PRIMARY KEY,
    title         TEXT NOT NULL DEFAULT '',
    channel_id    TEXT NOT NULL DEFAULT '',
    channel_title TEXT NOT NULL DEFAULT '',
    thumbnail     TEXT NOT NULL DEFAULT '',
    duration      INTEGER,
    position      REAL NOT NULL DEFAULT 0,
    watched_at    REAL NOT NULL,
    watch_count   INTEGER NOT NULL DEFAULT 1,
    completed     INTEGER NOT NULL DEFAULT 0,
    data          TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_history_time ON watch_history(watched_at DESC);
CREATE INDEX IF NOT EXISTS idx_history_channel ON watch_history(channel_id);

CREATE TABLE IF NOT EXISTS search_history (
    query       TEXT PRIMARY KEY,
    searched_at REAL NOT NULL,
    count       INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS playlists (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    kind        TEXT NOT NULL DEFAULT 'user',
    created_at  REAL NOT NULL,
    updated_at  REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS playlist_items (
    playlist_id INTEGER NOT NULL REFERENCES playlists(id) ON DELETE CASCADE,
    video_id    TEXT NOT NULL,
    position    INTEGER NOT NULL,
    added_at    REAL NOT NULL,
    data        TEXT NOT NULL DEFAULT '{}',
    PRIMARY KEY (playlist_id, video_id)
);
CREATE INDEX IF NOT EXISTS idx_playlist_items_pos ON playlist_items(playlist_id, position);

CREATE TABLE IF NOT EXISTS queue (
    position INTEGER PRIMARY KEY,
    video_id TEXT NOT NULL,
    data     TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS follows (
    channel_id  TEXT PRIMARY KEY,
    title       TEXT NOT NULL DEFAULT '',
    avatar      TEXT NOT NULL DEFAULT '',
    followed_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS hidden (
    kind       TEXT NOT NULL,
    item_id    TEXT NOT NULL,
    label      TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL,
    PRIMARY KEY (kind, item_id)
);

CREATE TABLE IF NOT EXISTS api_cache (
    key        TEXT PRIMARY KEY,
    value      TEXT NOT NULL,
    expires_at REAL NOT NULL,
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_api_cache_exp ON api_cache(expires_at);

CREATE TABLE IF NOT EXISTS notifications (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    kind       TEXT NOT NULL,
    title      TEXT NOT NULL,
    body       TEXT NOT NULL DEFAULT '',
    video_id   TEXT NOT NULL DEFAULT '',
    channel_id TEXT NOT NULL DEFAULT '',
    thumbnail  TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL,
    read       INTEGER NOT NULL DEFAULT 0,
    UNIQUE (kind, video_id)
);

CREATE TABLE IF NOT EXISTS feed_seen (
    channel_id     TEXT PRIMARY KEY,
    last_published REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS quota_usage (
    day   TEXT PRIMARY KEY,
    units INTEGER NOT NULL DEFAULT 0
);

INSERT INTO playlists (name, description, kind, created_at, updated_at)
SELECT 'Watch Later', 'Videos saved to watch later', 'watch_later', strftime('%s','now'), strftime('%s','now')
WHERE NOT EXISTS (SELECT 1 FROM playlists WHERE kind = 'watch_later');
"""
