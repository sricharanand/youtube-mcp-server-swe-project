"""QuotaLedger: records every API call and guards the daily budget (IF-SW-7, AUTH-6, AUTH-7)."""

from __future__ import annotations

from datetime import datetime
from typing import Protocol

from ytintel.domain.models import CostEstimate, LedgerEntry, QuotaUsage, ReservationId


class QuotaLedger(Protocol):
    def usage(self, now: datetime) -> QuotaUsage:
        """Searches and units used since the last midnight Pacific Time, and the next reset."""
        ...

    def try_reserve(self, estimate: CostEstimate, tool: str, now: datetime) -> ReservationId | None:
        """Check and hold `estimate` against today's remaining quota in one transaction.

        None if either bucket would go over (the caller raises QUOTA_INSUFFICIENT, AUTH-7).
        Every reservation returned must be passed to release() when the tool call ends,
        in a `finally`, whether the call succeeded or not.
        """
        ...

    def record(self, entry: LedgerEntry, reservation: ReservationId | None = None) -> None:
        """Store one call's cost, successful or not (IF-SW-7).

        With `reservation`, the cost is taken out of that hold rather than added on top,
        so overlapping calls to the same tool are never mixed up.
        """
        ...

    def release(self, reservation: ReservationId) -> None:
        """Free whatever is left of a reservation. Releasing twice, or after purge, is a no-op."""
        ...

    def purge(self, now: datetime) -> int:
        """Delete entries older than 30 days (DATA-5). Returns how many were deleted."""
        ...
