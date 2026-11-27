"""QuotaLedger: records every API call and guards the daily budget (IF-SW-7, AUTH-6, AUTH-7)."""

from __future__ import annotations

from datetime import datetime
from typing import Protocol

from ytintel.domain.models import CostEstimate, LedgerEntry, QuotaUsage


class QuotaLedger(Protocol):
    def usage(self, now: datetime) -> QuotaUsage:
        """Searches and units used since the last midnight Pacific Time, and the next reset."""
        ...

    def try_reserve(self, estimate: CostEstimate, tool: str, now: datetime) -> bool:
        """Check and hold `estimate` against today's remaining quota in one transaction.

        False if either bucket would go over (the caller raises QUOTA_INSUFFICIENT, AUTH-7).
        A reservation is released by the next record() calls for the same tool call, or
        when the tool call ends.
        """
        ...

    def record(self, entry: LedgerEntry) -> None:
        """Store one call's cost, successful or not (IF-SW-7)."""
        ...

    def purge(self, now: datetime) -> int:
        """Delete entries older than 30 days (DATA-5). Returns how many were deleted."""
        ...
