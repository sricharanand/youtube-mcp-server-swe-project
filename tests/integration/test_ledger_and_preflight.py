"""Quota ledger, Pacific-midnight reset and pre-flight (IF-SW-7, AUTH-6, AUTH-7, TQ-6)."""

from datetime import UTC, datetime

import pytest

from ytintel.adapters.storage import Database, SqliteQuotaLedger
from ytintel.adapters.storage.ledger_repo import pacific_day
from ytintel.domain.errors import ErrorCode, YtIntelError
from ytintel.domain.models import CostEstimate, LedgerEntry, QuotaBucket
from ytintel.observability.context import ToolCall, bind_call
from ytintel.services.preflight import reserved
from ytintel.services.quota_status import get_quota_status


def entry(at: datetime, cost: int, bucket: QuotaBucket = QuotaBucket.UNITS) -> LedgerEntry:
    method = "search.list" if bucket is QuotaBucket.SEARCH else "videos.list"
    return LedgerEntry(at, "t", method, bucket, cost, "ok")


@pytest.mark.req("IF-SW-7", "C-2")
@pytest.mark.parametrize(
    ("now", "next_reset"),
    [
        # standard time: Pacific midnight is 08:00 UTC
        (datetime(2026, 11, 28, 7, 59, tzinfo=UTC), datetime(2026, 11, 28, 8, tzinfo=UTC)),
        (datetime(2026, 11, 28, 8, 0, tzinfo=UTC), datetime(2026, 11, 29, 8, tzinfo=UTC)),
        # daylight time: 07:00 UTC
        (datetime(2026, 7, 1, 12, tzinfo=UTC), datetime(2026, 7, 2, 7, tzinfo=UTC)),
        # the 25-hour day on which the clocks go back
        (datetime(2026, 11, 1, 12, tzinfo=UTC), datetime(2026, 11, 2, 8, tzinfo=UTC)),
    ],
)
def test_reset_is_pacific_midnight(now: datetime, next_reset: datetime) -> None:
    assert pacific_day(now)[1] == next_reset


@pytest.mark.req("IF-SW-7", "AUTH-6")
def test_buckets_are_counted_separately_and_reset(db: Database, clock) -> None:
    ledger = SqliteQuotaLedger(db)
    ledger.record(entry(clock.now(), 1, QuotaBucket.SEARCH))
    ledger.record(entry(clock.now(), 50))
    usage = get_quota_status(ledger, clock)
    assert (usage.searches_used, usage.units_used) == (1, 50)
    assert (usage.searches_remaining, usage.units_remaining) == (99, 9950)
    clock.advance(days=1)
    assert get_quota_status(ledger, clock).units_used == 0


@pytest.mark.req("AUTH-7")
def test_search_bucket_refuses_even_though_units_remain(db: Database, clock) -> None:
    ledger = SqliteQuotaLedger(db)
    ledger.record(entry(clock.now(), 98, QuotaBucket.SEARCH))
    with pytest.raises(YtIntelError) as caught, reserved(ledger, clock, CostEstimate(3, 5), "t"):
        pytest.fail("must not run")
    assert caught.value.code is ErrorCode.QUOTA_INSUFFICIENT
    assert caught.value.details == {
        "limit": "searches",
        "requested": 3,
        "remaining": 2,
        "reset_at": "2026-11-29T08:00:00Z",
    }


@pytest.mark.req("AUTH-7", "FR-5.8", "BR-6")
@pytest.mark.parametrize(("left", "fits"), [(450, False), (451, True)])
def test_eight_video_create_needs_451_units(db: Database, clock, left: int, fits: bool) -> None:
    ledger = SqliteQuotaLedger(db)
    ledger.record(entry(clock.now(), 10_000 - left))
    reservation = ledger.try_reserve(CostEstimate(0, 451), "create_playlist", clock.now())
    assert (reservation is not None) is fits


@pytest.mark.req("AUTH-7")
def test_holds_block_others_and_calls_come_out_of_the_hold(db: Database, clock) -> None:
    ledger = SqliteQuotaLedger(db, unit_limit=100)
    first = ledger.try_reserve(CostEstimate(0, 60), "a", clock.now())
    assert first is not None
    assert ledger.try_reserve(CostEstimate(0, 60), "b", clock.now()) is None
    ledger.record(entry(clock.now(), 10), first)
    # 10 used + 50 still held: 40 are free, not 30.
    assert ledger.try_reserve(CostEstimate(0, 40), "b", clock.now()) is not None


@pytest.mark.req("AUTH-7")
def test_release_frees_the_rest_and_dead_holds_expire(db: Database, clock) -> None:
    ledger = SqliteQuotaLedger(db, unit_limit=100)
    held = ledger.try_reserve(CostEstimate(0, 100), "a", clock.now())
    assert held is not None
    ledger.release(held)
    ledger.release(held)  # twice is harmless
    assert ledger.try_reserve(CostEstimate(0, 100), "crashed", clock.now()) is not None
    clock.advance(minutes=16)
    assert ledger.try_reserve(CostEstimate(0, 100), "b", clock.now()) is not None


@pytest.mark.req("AUTH-7")
def test_preflight_releases_after_a_failure_and_binds_the_call(db: Database, clock) -> None:
    ledger = SqliteQuotaLedger(db, unit_limit=100)
    with bind_call(ToolCall("t")) as call:
        with pytest.raises(RuntimeError), reserved(ledger, clock, CostEstimate(0, 100), "t") as r:
            assert call.reservation == r
            raise RuntimeError("boom")
        assert call.reservation is None
    assert ledger.try_reserve(CostEstimate(0, 100), "next", clock.now()) is not None


@pytest.mark.req("DATA-5")
def test_entries_are_deleted_after_30_days(db: Database, clock) -> None:
    ledger = SqliteQuotaLedger(db)
    ledger.record(entry(clock.now(), 1))
    clock.advance(days=29)
    assert ledger.purge(clock.now()) == 0
    clock.advance(days=1)
    assert ledger.purge(clock.now()) == 1
