"""The one SQLite file: connection, migrations and transactions (IF-SW-8, DATA-1).

A connection is opened per operation, so threads never share one. WAL mode and a busy
timeout let two tool calls (or two server processes) work on the file at once; writes that
must be atomic use `BEGIN IMMEDIATE`.

Times are stored as Unix seconds (UTC).
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

BUSY_TIMEOUT_SECONDS = 10

# Append only. Never edit a migration that has shipped; add a new one.
MIGRATIONS: tuple[str, ...] = (
    """
    CREATE TABLE video_cache (
        id TEXT PRIMARY KEY, payload TEXT NOT NULL, stored_at REAL NOT NULL
    );
    CREATE TABLE channel_cache (
        id TEXT PRIMARY KEY, payload TEXT NOT NULL, stored_at REAL NOT NULL
    );
    CREATE TABLE category_cache (
        region TEXT PRIMARY KEY, payload TEXT NOT NULL, stored_at REAL NOT NULL
    );
    CREATE TABLE quota_ledger (
        seq INTEGER PRIMARY KEY, at REAL NOT NULL, tool TEXT NOT NULL, method TEXT NOT NULL,
        bucket TEXT NOT NULL, cost INTEGER NOT NULL, outcome TEXT NOT NULL
    );
    CREATE INDEX quota_ledger_at ON quota_ledger (at);
    CREATE TABLE quota_reservation (
        id TEXT PRIMARY KEY, tool TEXT NOT NULL, searches_left INTEGER NOT NULL,
        units_left INTEGER NOT NULL, created_at REAL NOT NULL
    );
    CREATE TABLE pending_preview (
        token_hash TEXT PRIMARY KEY, video_ids TEXT NOT NULL, default_title TEXT NOT NULL,
        created_at REAL NOT NULL, expires_at REAL NOT NULL, status TEXT NOT NULL,
        closed_at REAL
    );
    """,
    # 2: the preview's total duration, shown when create_playlist asks the user (IF-UI-5).
    """
    ALTER TABLE pending_preview ADD COLUMN total_seconds INTEGER NOT NULL DEFAULT 0;
    """,
)


def to_epoch(moment: datetime) -> float:
    if moment.tzinfo is None:
        raise ValueError("datetimes must be timezone-aware")
    return moment.timestamp()


def from_epoch(seconds: float) -> datetime:
    return datetime.fromtimestamp(seconds, UTC)


class Database:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._migrate()

    def _open(self) -> sqlite3.Connection:
        # isolation_level=None: we write BEGIN and COMMIT ourselves.
        conn = sqlite3.connect(self.path, timeout=BUSY_TIMEOUT_SECONDS, isolation_level=None)
        conn.execute("PRAGMA secure_delete = ON")  # deleted rows are overwritten (DATA-6)
        return conn

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """For reads and single statements, which SQLite makes atomic on its own."""
        conn = self._open()
        try:
            yield conn
        finally:
            conn.close()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Take the write lock up front, so check-then-write cannot be interleaved."""
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
            except BaseException:
                conn.execute("ROLLBACK")
                raise
            conn.execute("COMMIT")

    def _migrate(self) -> None:
        with self.connect() as conn:
            conn.execute("PRAGMA journal_mode = WAL")
        with self.transaction() as conn:
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            for number, script in enumerate(MIGRATIONS[version:], start=version + 1):
                for statement in script.split(";"):
                    if statement.strip():
                        conn.execute(statement)
                conn.execute(f"PRAGMA user_version = {number:d}")

    def files(self) -> tuple[Path, ...]:
        """The database file and its WAL side files, whether or not they exist."""
        return tuple(self.path.with_name(self.path.name + s) for s in ("", "-wal", "-shm"))
