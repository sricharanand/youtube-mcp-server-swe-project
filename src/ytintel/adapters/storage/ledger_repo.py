"""QuotaLedger on SQLite (IF-SW-7, AUTH-6, AUTH-7, DATA-5).

Both buckets count from the last midnight in Pacific Time, so daylight saving is handled by
the time zone database and not by a fixed offset.
"""

from __future__ import annotations

import secrets
import sqlite3
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from ytintel.adapters.storage.db import Database, to_epoch
from ytintel.domain.cost_model import SEARCH_LIMIT, UNIT_LIMIT
from ytintel.domain.models import (
    CostEstimate,
    LedgerEntry,
    QuotaBucket,
    QuotaUsage,
    ReservationId,
)

PACIFIC = ZoneInfo("America/Los_Angeles")
KEEP_FOR = timedelta(days=30)  # DATA-5
# A hold left behind by a process that died before release(). Longer than any tool call,
# including a 5-minute sign-in.
RESERVATION_TTL = timedelta(minutes=15)


def pacific_day(now: datetime) -> tuple[datetime, datetime]:
    """The last midnight and the next midnight in Pacific Time, as UTC instants."""
    today = now.astimezone(PACIFIC).date()
    start = datetime.combine(today, time(), PACIFIC)
    end = datetime.combine(today + timedelta(days=1), time(), PACIFIC)
    return start.astimezone(now.tzinfo), end.astimezone(now.tzinfo)


class SqliteQuotaLedger:
    def __init__(
        self, db: Database, *, search_limit: int = SEARCH_LIMIT, unit_limit: int = UNIT_LIMIT
    ) -> None:
        self._db = db
        self._search_limit = search_limit
        self._unit_limit = unit_limit

    def _used(self, conn: sqlite3.Connection, now: datetime) -> dict[str, int]:
        start, end = pacific_day(now)
        rows = conn.execute(
            "SELECT bucket, SUM(cost) FROM quota_ledger WHERE at >= ? AND at < ? GROUP BY bucket",
            (to_epoch(start), to_epoch(end)),
        ).fetchall()
        return dict(rows)

    def usage(self, now: datetime) -> QuotaUsage:
        with self._db.connect() as conn:
            used = self._used(conn, now)
        return QuotaUsage(
            searches_used=used.get(QuotaBucket.SEARCH, 0),
            searches_limit=self._search_limit,
            units_used=used.get(QuotaBucket.UNITS, 0),
            units_limit=self._unit_limit,
            resets_at=pacific_day(now)[1],
        )

    def try_reserve(self, estimate: CostEstimate, tool: str, now: datetime) -> ReservationId | None:
        with self._db.transaction() as conn:
            conn.execute(
                "DELETE FROM quota_reservation WHERE created_at <= ?",
                (to_epoch(now - RESERVATION_TTL),),
            )
            used = self._used(conn, now)
            held_searches, held_units = conn.execute(
                "SELECT COALESCE(SUM(searches_left), 0), COALESCE(SUM(units_left), 0) "
                "FROM quota_reservation"
            ).fetchone()
            free_searches = self._search_limit - used.get(QuotaBucket.SEARCH, 0) - held_searches
            free_units = self._unit_limit - used.get(QuotaBucket.UNITS, 0) - held_units
            if estimate.searches > max(0, free_searches) or estimate.units > max(0, free_units):
                return None
            reservation = ReservationId(secrets.token_hex(8))
            conn.execute(
                "INSERT INTO quota_reservation VALUES (?, ?, ?, ?, ?)",
                (reservation, tool, estimate.searches, estimate.units, to_epoch(now)),
            )
        return reservation

    def record(self, entry: LedgerEntry, reservation: ReservationId | None = None) -> None:
        searches = entry.cost if entry.bucket is QuotaBucket.SEARCH else 0
        units = entry.cost if entry.bucket is QuotaBucket.UNITS else 0
        with self._db.transaction() as conn:
            conn.execute(
                "INSERT INTO quota_ledger (at, tool, method, bucket, cost, outcome) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    to_epoch(entry.at),
                    entry.tool,
                    entry.method,
                    entry.bucket.value,
                    entry.cost,
                    entry.outcome,
                ),
            )
            if reservation is not None:
                conn.execute(
                    "UPDATE quota_reservation SET searches_left = MAX(0, searches_left - ?), "
                    "units_left = MAX(0, units_left - ?) WHERE id = ?",
                    (searches, units, reservation),
                )

    def release(self, reservation: ReservationId) -> None:
        with self._db.connect() as conn:
            conn.execute("DELETE FROM quota_reservation WHERE id = ?", (reservation,))

    def purge(self, now: datetime) -> int:
        with self._db.connect() as conn:
            conn.execute(
                "DELETE FROM quota_reservation WHERE created_at <= ?",
                (to_epoch(now - RESERVATION_TTL),),
            )
            return conn.execute(
                "DELETE FROM quota_ledger WHERE at <= ?", (to_epoch(now - KEEP_FOR),)
            ).rowcount
