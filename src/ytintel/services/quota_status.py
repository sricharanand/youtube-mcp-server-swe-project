"""get_quota_status: local numbers only, no API call and no quota cost (AUTH-6, PERF-3)."""

from __future__ import annotations

from ytintel.domain.models import QuotaUsage
from ytintel.ports.clock import Clock
from ytintel.ports.quota import QuotaLedger


def get_quota_status(ledger: QuotaLedger, clock: Clock) -> QuotaUsage:
    return ledger.usage(clock.now())
