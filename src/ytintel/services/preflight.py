"""Check and hold a workflow's quota before its first API call (AUTH-7, BR-6, FR-5.8)."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from ytintel.domain.errors import ErrorCode, YtIntelError
from ytintel.domain.models import CostEstimate, ReservationId
from ytintel.observability.context import current_call
from ytintel.ports.clock import Clock
from ytintel.ports.quota import QuotaLedger


def _refusal(ledger: QuotaLedger, clock: Clock, estimate: CostEstimate) -> YtIntelError:
    usage = ledger.usage(clock.now())
    # Report the bucket that is short; if both are, the scarce one (searches).
    if estimate.searches > usage.searches_remaining:
        requested, remaining, limit = (estimate.searches, usage.searches_remaining, "searches")
    else:
        requested, remaining, limit = (estimate.units, usage.units_remaining, "units")
    return YtIntelError(
        ErrorCode.QUOTA_INSUFFICIENT,
        details={
            "limit": limit,
            "requested": requested,
            "remaining": remaining,
            "reset_at": usage.resets_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
        },
    )


@contextmanager
def reserved(
    ledger: QuotaLedger, clock: Clock, estimate: CostEstimate, tool: str
) -> Iterator[ReservationId]:
    """Hold `estimate` for the duration of the block; raise QUOTA_INSUFFICIENT if it won't fit.

    Calls made inside the block are taken out of the hold, and whatever is left is freed
    when the block ends, however it ends.
    """
    reservation = ledger.try_reserve(estimate, tool, clock.now())
    if reservation is None:
        raise _refusal(ledger, clock, estimate)
    call = current_call()
    previous = call.reservation if call else None
    if call:
        call.reservation = reservation
    try:
        yield reservation
    finally:
        if call:
            call.reservation = previous
        ledger.release(reservation)
