"""analyse_engagement service (FR-4.1 to FR-4.6, AUTH-7, DATA-3, SEC-2)."""

import json
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest

from ytintel.adapters.storage import Database, SqliteQuotaLedger
from ytintel.adapters.youtube.fixture_provider import FixtureYouTubeProvider
from ytintel.domain import cost_model
from ytintel.domain.errors import ErrorCode, YtIntelError
from ytintel.domain.models import LedgerEntry, Period, QuotaBucket
from ytintel.services import engagement

SYNTHETIC = Path(__file__).parents[1] / "fixtures" / "users" / "synthetic_user.json"
# The test clock reads 2026-11-28, so the default period is 2025-12-01 to 2026-11-28.
DEFAULT = Period(date(2025, 12, 1), date(2026, 11, 28))


def vid(n: int) -> str:
    return f"fx{n:09d}"


def stamp(day: str) -> str:
    return f"{day}T12:00:00+00:00"


def video(n: int, *, channel: int = 1, category: str = "27", seconds: int = 600) -> dict[str, Any]:
    return {
        "id": vid(n),
        "title": f"video {n}",
        "channel_id": f"UCfixture{channel:015d}",
        "channel_title": f"Channel {channel}",
        "category_id": category,
        "duration_seconds": seconds,
    }


def data() -> dict[str, Any]:
    """Six liked videos in 2026 (3 channels, 2 categories), one in 2025, a playlist, 2 subs."""
    likes = [
        ("2026-02-10", 1, 1, "27", 299),
        ("2026-02-11", 2, 1, "27", 300),
        ("2026-05-02", 3, 2, "10", 1500),
        ("2026-05-03", 4, 2, "10", 3600),
        ("2026-09-20", 5, 3, "27", 0),  # a live stream
        ("2026-09-21", 6, 3, "27", 1199),
        ("2025-03-05", 7, 1, "27", 600),  # before the default period
    ]
    return {
        "videos": [video(n, channel=c, category=cat, seconds=s) for _, n, c, cat, s in likes]
        + [video(8, channel=4, category="10", seconds=800)],
        "categories": [{"id": "27", "title": "Education"}, {"id": "10", "title": "Music"}],
        "user": {
            "liked": [{"video_id": vid(n), "added_at": stamp(day)} for day, n, *_ in likes],
            "playlists": {"PLa": [{"video_id": vid(8), "added_at": stamp("2026-06-01")}]},
            "subscriptions": [
                {"channel_id": "UCfixture000000000000001", "subscribed_at": stamp("2026-02-20")},
                {"channel_id": "UCfixture000000000000002", "subscribed_at": stamp("2026-02-21")},
            ],
        },
    }


def run(provider: FixtureYouTubeProvider, db: Database, clock, **kw: Any):
    return engagement.run(provider=provider, ledger=SqliteQuotaLedger(db), clock=clock, **kw)


@pytest.mark.req("FR-4.1", "FR-4.2", "FR-4.3", "FR-4.4", "FR-4.6")
def test_the_default_report_covers_twelve_months_and_has_every_field(db: Database, clock) -> None:
    provider = FixtureYouTubeProvider(data())
    report = run(provider, db, clock)
    assert report.comparison is None
    assert report.current.period == DEFAULT
    assert len(report.current.monthly_trend) == 12
    assert [c.videos for c in report.current.top_channels] == [2, 2, 2, 1]
    assert [(c.category_id, c.category_title, c.videos) for c in report.current.top_categories] == [
        ("27", "Education", 4),
        ("10", "Music", 3),
    ]
    assert report.current.duration_histogram == {
        "under_5": 1,
        "5_to_10": 1,
        "10_to_20": 1,
        "20_to_60": 1,
        "60_plus": 1,
    }
    assert report.current.excluded_videos == 1  # the live stream
    by_month = {m.month: m for m in report.current.monthly_trend}
    assert by_month["2026-02"].liked == 2 and by_month["2026-02"].new_subscriptions == 2
    assert by_month["2026-03"].liked == 0


@pytest.mark.req("FR-4.1")
def test_the_report_reads_the_user_and_writes_and_searches_nothing(db: Database, clock) -> None:
    provider = FixtureYouTubeProvider(data())
    run(provider, db, clock)
    assert provider.write_count == 0
    assert provider.count("search_videos", "search_channels") == 0
    assert provider.count("liked_videos", "my_playlists", "subscriptions") == 3
    assert provider.count("get_videos") == 1  # one batch for everything in the period
    assert provider.count("get_categories") == 1


@pytest.mark.req("FR-4.1")
def test_only_videos_added_in_the_period_are_fetched(db: Database, clock) -> None:
    provider = FixtureYouTubeProvider(data())
    run(provider, db, clock)
    fetched = next(args for name, args in provider.calls if name == "get_videos")[0]
    assert vid(7) not in fetched  # liked in 2025, before the period
    assert vid(8) in fetched  # a playlist video added in June


@pytest.mark.req("FR-4.5")
def test_two_periods_are_each_reported_from_one_read(db: Database, clock) -> None:
    provider = FixtureYouTubeProvider(data())
    first = Period(date(2026, 1, 1), date(2026, 4, 30))
    second = Period(date(2026, 5, 1), date(2026, 8, 31))
    report = run(provider, db, clock, period=first, compare_period=second)
    assert report.comparison is not None
    assert report.current.period == first and report.comparison.period == second
    assert sum(m.liked for m in report.current.monthly_trend) == 2
    assert sum(m.liked for m in report.comparison.monthly_trend) == 2
    assert provider.count("get_videos") == 1


@pytest.mark.req("FR-4.5")
def test_compare_period_alone_is_compared_with_the_default_period(db: Database, clock) -> None:
    older = Period(date(2025, 1, 1), date(2025, 6, 30))
    report = run(FixtureYouTubeProvider(data()), db, clock, compare_period=older)
    assert report.current.period == DEFAULT
    assert report.comparison is not None and report.comparison.period == older
    assert report.comparison.top_channels[0].channel_id.endswith("1")  # the 2025 like


@pytest.mark.req("FR-4.5", "SEC-2")
@pytest.mark.parametrize(
    ("period", "compare"),
    [
        (Period(date(2026, 5, 1), date(2026, 4, 1)), None),
        (Period(date(2026, 1, 1), date(2026, 6, 30)), Period(date(2026, 6, 30), date(2026, 9, 1))),
        (None, Period(date(2026, 3, 1), date(2026, 4, 1))),  # inside the default period
        (Period(date(1, 1, 1), date(9999, 12, 31)), None),  # far longer than 36 months
    ],
)
def test_a_bad_period_is_rejected_with_no_call_and_no_quota_used(
    db: Database, clock, period: Period | None, compare: Period | None
) -> None:
    ledger = SqliteQuotaLedger(db)
    provider = FixtureYouTubeProvider(data())
    with pytest.raises(YtIntelError) as caught:
        engagement.run(period, compare, provider=provider, ledger=ledger, clock=clock)
    assert caught.value.code is ErrorCode.INVALID_INPUT
    assert provider.calls == []
    usage = ledger.usage(clock.now())
    assert (usage.searches_used, usage.units_used) == (0, 0)


@pytest.mark.req("FR-4.6")
def test_a_period_with_no_activity_gives_zeros_and_fetches_nothing(db: Database, clock) -> None:
    provider = FixtureYouTubeProvider(data())
    quiet = Period(date(2024, 1, 1), date(2024, 3, 31))
    report = run(provider, db, clock, period=quiet)
    assert report.current.top_channels == () and report.current.top_categories == ()
    assert [m.month for m in report.current.monthly_trend] == ["2024-01", "2024-02", "2024-03"]
    assert provider.count("get_videos", "get_categories") == 0


@pytest.mark.req("FR-4.6")
def test_a_user_with_no_activity_at_all_gets_a_report_not_an_error(db: Database, clock) -> None:
    report = run(FixtureYouTubeProvider({"user": {}}), db, clock)
    assert len(report.current.monthly_trend) == 12
    assert report.current.excluded_videos == 0


@pytest.mark.req("FR-4.1")
def test_a_user_who_has_not_signed_in_gets_auth_required_and_no_other_data_call(
    db: Database, clock
) -> None:
    provider = FixtureYouTubeProvider(data())
    provider.fail_on("liked_videos", 1, ErrorCode.AUTH_REQUIRED)
    with pytest.raises(YtIntelError) as caught:
        run(provider, db, clock)
    assert caught.value.code is ErrorCode.AUTH_REQUIRED
    assert provider.count("my_playlists", "playlist_items", "subscriptions") == 0
    assert provider.count("get_videos", "get_categories") == 0


@pytest.mark.req("AUTH-7")
def test_not_enough_units_refuses_before_any_call(db: Database, clock) -> None:
    ledger = SqliteQuotaLedger(db)
    ledger.record(LedgerEntry(clock.now(), "t", "videos.list", QuotaBucket.UNITS, 9_990, "ok"))
    provider = FixtureYouTubeProvider(data())
    with pytest.raises(YtIntelError) as caught:
        engagement.run(provider=provider, ledger=ledger, clock=clock)
    assert caught.value.code is ErrorCode.QUOTA_INSUFFICIENT
    assert provider.calls == []


@pytest.mark.req("AUTH-7", "PERF-2")
def test_a_run_uses_no_searches_and_stays_within_the_estimate(db: Database, clock) -> None:
    ledger = SqliteQuotaLedger(db)
    provider = FixtureYouTubeProvider(data(), ledger=ledger, clock=clock)
    engagement.run(provider=provider, ledger=ledger, clock=clock)
    usage = ledger.usage(clock.now())
    assert usage.searches_used == 0
    assert 0 < usage.units_used <= cost_model.engagement().units


@pytest.mark.req("FR-4.3", "FR-4.6")
def test_the_synthetic_user_adds_up(db: Database, clock) -> None:
    payload = json.loads(SYNTHETIC.read_text(encoding="utf-8"))
    report = run(FixtureYouTubeProvider(payload), db, clock)

    def in_default(moment: str) -> bool:
        return DEFAULT.start <= datetime.fromisoformat(moment).astimezone(UTC).date() <= DEFAULT.end

    expected = sum(in_default(i["added_at"]) for i in payload["user"]["liked"])
    assert sum(m.liked for m in report.current.monthly_trend) == expected > 0
    channels = sum(c.videos for c in report.current.top_channels)
    assert 0 < channels <= len(payload["videos"])
