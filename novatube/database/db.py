"""SQLite access with one connection per thread (WAL mode) and versioned migrations."""
from __future__ import annotations

import logging
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Sequence

from novatube.database.migrations import MIGRATIONS

log = logging.getLogger(__name__)


class Database:
    """Thread-safe facade. Background workers read/write the API cache concurrently with the UI."""

    def __init__(self, path: str | Path):
        self._memory = str(path) == ":memory:"
        if self._memory:
            # Shared-cache in-memory database so every thread sees the same data (tests).
            self._uri = f"file:novatube-{uuid.uuid4().hex}?mode=memory&cache=shared"
        else:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            self._uri = str(path)
        self.path = str(path)
        self._local = threading.local()
        self._lock = threading.Lock()
        # Shared-cache memory databases (demo mode, tests) fail concurrent writers immediately with
        # "table is locked" instead of waiting, so all access to them goes through one connection + lock.
        # File databases use per-thread connections and WAL, where writers wait (busy_timeout).
        self._serial = threading.RLock() if self._memory else None
        self._connections: list[sqlite3.Connection] = []
        self._keepalive = self._connect()  # keeps a memory DB alive; also the main-thread connection
        self._local.conn = self._keepalive
        self._migrate()

    # ------------------------------------------------------------------ connections
    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(
            self._uri, timeout=15, check_same_thread=False, isolation_level=None, uri=self._memory
        )
        conn.row_factory = sqlite3.Row
        if not self._memory:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=15000")
        with self._lock:
            self._connections.append(conn)
        return conn

    @property
    def conn(self) -> sqlite3.Connection:
        if self._serial is not None:
            return self._keepalive
        conn = getattr(self._local, "conn", None)
        if conn is None:
            conn = self._connect()
            self._local.conn = conn
        return conn

    def close(self) -> None:
        with self._lock:
            for conn in self._connections:
                try:
                    conn.close()
                except sqlite3.Error:
                    pass
            self._connections.clear()

    # ------------------------------------------------------------------ helpers
    @contextmanager
    def _guard(self) -> Iterator[None]:
        if self._serial is None:
            yield
        else:
            with self._serial:
                yield

    def execute(self, sql: str, params: Sequence[Any] | dict = ()) -> sqlite3.Cursor:
        with self._guard():
            return self.conn.execute(sql, params)

    def executemany(self, sql: str, rows: list[Sequence[Any]]) -> None:
        with self.transaction() as conn:
            conn.executemany(sql, rows)

    def query(self, sql: str, params: Sequence[Any] | dict = ()) -> list[sqlite3.Row]:
        with self._guard():
            return self.conn.execute(sql, params).fetchall()

    def query_one(self, sql: str, params: Sequence[Any] | dict = ()) -> sqlite3.Row | None:
        with self._guard():
            return self.conn.execute(sql, params).fetchone()

    def scalar(self, sql: str, params: Sequence[Any] | dict = (), default: Any = None) -> Any:
        with self._guard():
            row = self.conn.execute(sql, params).fetchone()
        return default if row is None or row[0] is None else row[0]

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        with self._guard():
            conn = self.conn
            if conn.in_transaction:  # nested use joins the outer transaction
                yield conn
                return
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
            except BaseException:
                conn.execute("ROLLBACK")
                raise
            else:
                conn.execute("COMMIT")

    # ------------------------------------------------------------------ migrations
    def _migrate(self) -> None:
        current = self.scalar("PRAGMA user_version", default=0)
        for version, sql in MIGRATIONS:
            if version <= current:
                continue
            log.info("Applying database migration %s", version)
            conn = self.conn
            conn.execute("BEGIN IMMEDIATE")
            try:
                for statement in _split_sql(sql):
                    conn.execute(statement)
                conn.execute(f"PRAGMA user_version = {int(version)}")
            except BaseException:
                conn.execute("ROLLBACK")
                raise
            conn.execute("COMMIT")

    @property
    def schema_version(self) -> int:
        return int(self.scalar("PRAGMA user_version", default=0))

    def file_size(self) -> int:
        if self._memory:
            return 0
        total = 0
        for suffix in ("", "-wal", "-shm"):
            p = Path(self.path + suffix)
            if p.exists():
                total += p.stat().st_size
        return total


def _split_sql(script: str) -> list[str]:
    """Split a migration script into statements (no triggers/procedures in our schema)."""
    statements, buf = [], []
    for line in script.splitlines():
        buf.append(line)
        candidate = "\n".join(buf).strip()
        if candidate.endswith(";") and sqlite3.complete_statement(candidate):
            statements.append(candidate)
            buf = []
    tail = "\n".join(buf).strip()
    if tail:
        statements.append(tail)
    return statements
