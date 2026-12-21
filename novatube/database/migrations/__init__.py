"""Ordered schema migrations. Each entry is (version, sql). PRAGMA user_version tracks progress."""
from novatube.database.migrations import m001_initial

MIGRATIONS: list[tuple[int, str]] = [
    (1, m001_initial.SQL),
]
