"""SQLite adapters: one database file for cache, quota ledger and previews (IF-SW-8)."""

from __future__ import annotations

from datetime import datetime

from ytintel.adapters.storage.cache_repo import SqliteMetadataCache
from ytintel.adapters.storage.db import Database
from ytintel.adapters.storage.ledger_repo import SqliteQuotaLedger
from ytintel.adapters.storage.preview_repo import SqlitePreviewStore

__all__ = [
    "Database",
    "SqliteMetadataCache",
    "SqlitePreviewStore",
    "SqliteQuotaLedger",
    "housekeeping",
]


def housekeeping(db: Database, now: datetime) -> None:
    """Delete everything past its keep time (DATA-1, DATA-4, DATA-5, LEG-2).

    Run it when the server starts. It makes no API call, so BR-6 is not affected.
    """
    SqliteMetadataCache(db).purge(now)
    SqlitePreviewStore(db).purge(now)
    SqliteQuotaLedger(db).purge(now)
