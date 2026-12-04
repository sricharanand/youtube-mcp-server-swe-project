"""Engagement metrics, periods and their edge cases (FR-4.1 to FR-4.6)."""

from datetime import UTC, date, datetime, timedelta, timezone

import pytest

from ytintel.domain.engagement import (
    MAX_PERIOD_MONTHS,
    check_periods,
    compute_metrics,
    default_period,
    in_period,
    month_count,
    months_in,
    video_ids_in,
)
from ytintel.domain.errors import ErrorCode, YtIntelError
from ytintel.domain.models import (
    ActivityItem,
    CategoryId,
    ChannelId,
    Period,
    Subscription,
    Untrusted,
    Video,
    VideoId,
)

YEAR = Period(date(2026, 1, 1), date(2026, 12, 31))
NOON = timedelta(hours=12)


def when(day: date) -> datetime:
    return datetime(day.year, day.month, day.day, tzinfo=UTC) + NOON


def vid(n: int) -> VideoId:
    return VideoId(f"fx{n:09d}")


def cid(n: int) -> ChannelId:
    return ChannelId(f"UCfixture{n:015d}")


def video(
    n: int, *, channel: int = 1, category: str = "27", seconds: int = 600, public: bool = True
) -> Video:
    return Video(
        id=vid(n),
        title=Untrusted(f"video {n}"),
        description=Untrusted(""),
        tags=(),
        channel_id=cid(channel),
        channel_title=Untrusted(f"Channel {channel}"),
        category_id=CategoryId(category),
        duration_seconds=seconds,
        published_at=datetime(2026, 1, 1, tzinfo=UTC),
        language="en",
        is_public=public,
        age_restricted=False,
        live_status="none",
    )


def liked(*numbers: int, day: date = date(2026, 6, 15)) -> list[ActivityItem]:
    return [ActivityItem(vid(n), when(day)) for n in numbers]


def metrics(
    period: Period = YEAR,
    *,
    likes: list[ActivityItem] | None = None,
    playlists: list[ActivityItem] | None = None,
    subs: list[Subscription] | None = None,
    videos: list[Video] | None = None,
    categories: dict[str, str] | None = None,
):
    return compute_metrics(
        period,
        liked=likes or [],
        playlist_items=playlists or [],
        subscriptions=subs or [],
        videos={v.id: v for v in videos or []},
        categories={CategoryId(k): v for k, v in (categories or {}).items()},
    )


# --------------------------------------------------------------------------- FR-4.1


@pytest.mark.req("FR-4.1")
def test_channels_are_listed_by_distinct_video_count_highest_first() -> None:
    counts = {1: 12, 2: 9, 3: 8, 4: 5, 5: 4, 6: 2}  # 40 videos from 6 channels
    videos, n = [], 0
    for channel, count in counts.items():
        for _ in range(count):
            n += 1
            videos.append(video(n, channel=channel))
    result = metrics(likes=liked(*range(1, n + 1)), videos=videos)
    assert [(c.channel_id, c.videos) for c in result.top_channels] == [
        (cid(channel), count) for channel, count in counts.items()
    ]


@pytest.mark.req("FR-4.1")
def test_a_video_that_is_liked_and_in_a_playlist_counts_once() -> None:
    result = metrics(likes=liked(1), playlists=liked(1, 2), videos=[video(1), video(2)])
    assert [c.videos for c in result.top_channels] == [2]


@pytest.mark.req("FR-4.1")
def test_only_the_top_ten_channels_are_listed_and_ties_go_by_channel_id() -> None:
    videos = [video(n, channel=n) for n in range(1, 13)]  # 12 channels with 1 video each
    result = metrics(likes=liked(*range(1, 13)), videos=videos)
    assert [c.channel_id for c in result.top_channels] == [cid(n) for n in range(1, 11)]


@pytest.mark.req("FR-4.1")
def test_playlist_videos_count_towards_channels_but_not_the_histogram() -> None:
    result = metrics(playlists=liked(1), videos=[video(1, seconds=100)])
    assert [c.videos for c in result.top_channels] == [1]
    assert sum(result.duration_histogram.values()) == 0


@pytest.mark.req("FR-4.1")
def test_activity_outside_the_period_is_ignored() -> None:
    old = liked(1, day=date(2025, 12, 31))
    new = liked(2, day=date(2027, 1, 1))
    result = metrics(likes=[*old, *new], videos=[video(1), video(2)])
    assert result.top_channels == ()


# --------------------------------------------------------------------------- FR-4.2


@pytest.mark.req("FR-4.2")
def test_five_categories_with_the_most_videos_are_listed_in_descending_order() -> None:
    sizes = {"10": 9, "20": 7, "22": 5, "24": 4, "25": 3, "26": 1, "27": 1}  # 30 videos, 7 types
    videos, n = [], 0
    for category, count in sizes.items():
        for _ in range(count):
            n += 1
            videos.append(video(n, category=category))
    result = metrics(
        likes=liked(*range(1, n + 1)), videos=videos, categories={"10": "Music", "20": "Gaming"}
    )
    assert [(c.category_id, c.videos) for c in result.top_categories] == [
        ("10", 9),
        ("20", 7),
        ("22", 5),
        ("24", 4),
        ("25", 3),
    ]
    assert result.top_categories[0].category_title == "Music"


@pytest.mark.req("FR-4.2")
def test_fewer_than_five_categories_lists_what_there_is() -> None:
    videos = [video(1, category="10"), video(2, category="20"), video(3, category="20")]
    result = metrics(likes=liked(1, 2, 3), videos=videos)
    assert [c.category_id for c in result.top_categories] == ["20", "10"]
    assert result.top_categories[0].category_title == "Unknown"  # no name from YouTube


# --------------------------------------------------------------------------- FR-4.3


@pytest.mark.req("FR-4.3")
def test_every_month_of_a_six_month_period_has_an_entry_with_its_counts() -> None:
    period = Period(date(2026, 1, 1), date(2026, 6, 30))
    likes = [
        item
        for month in range(1, 7)
        for item in liked(month * 10, month * 10 + 1, day=date(2026, month, 5))
    ]
    subs = [Subscription(cid(1), Untrusted("x"), when(date(2026, 3, 9)))]
    result = metrics(period, likes=likes, subs=subs, videos=[])
    assert [m.month for m in result.monthly_trend] == [f"2026-0{m}" for m in range(1, 7)]
    assert [m.liked for m in result.monthly_trend] == [2] * 6
    assert [m.new_subscriptions for m in result.monthly_trend] == [0, 0, 1, 0, 0, 0]


@pytest.mark.req("FR-4.3")
def test_a_month_without_activity_is_present_with_zero_counts() -> None:
    period = Period(date(2026, 1, 1), date(2026, 3, 31))
    result = metrics(period, likes=liked(1, day=date(2026, 1, 20)), videos=[video(1)])
    assert [(m.month, m.liked, m.new_subscriptions) for m in result.monthly_trend] == [
        ("2026-01", 1, 0),
        ("2026-02", 0, 0),
        ("2026-03", 0, 0),
    ]


@pytest.mark.req("FR-4.3")
def test_months_across_a_year_end_are_in_order() -> None:
    assert months_in(Period(date(2025, 11, 20), date(2026, 2, 3))) == [
        "2025-11",
        "2025-12",
        "2026-01",
        "2026-02",
    ]


@pytest.mark.req("FR-4.3")
def test_the_monthly_like_count_ignores_playlist_videos() -> None:
    result = metrics(playlists=liked(1, 2), videos=[video(1), video(2)])
    assert sum(m.liked for m in result.monthly_trend) == 0


# --------------------------------------------------------------------------- FR-4.4


@pytest.mark.req("FR-4.4")
def test_each_bucket_gets_exactly_the_video_on_its_edge() -> None:
    lengths = [299, 300, 1199, 1500, 3600]  # PT4M59S, PT5M, PT19M59S, PT25M, PT1H
    videos = [video(n, seconds=s) for n, s in enumerate(lengths, start=1)]
    result = metrics(likes=liked(*range(1, 6)), videos=videos)
    assert result.duration_histogram == {
        "under_5": 1,
        "5_to_10": 1,
        "10_to_20": 1,
        "20_to_60": 1,
        "60_plus": 1,
    }
    assert result.excluded_videos == 0


@pytest.mark.req("FR-4.4")
def test_boundaries_belong_to_the_longer_bucket() -> None:
    lengths = [600, 1200]  # exactly 10 and 20 minutes
    result = metrics(
        likes=liked(1, 2), videos=[video(n, seconds=s) for n, s in enumerate(lengths, 1)]
    )
    assert result.duration_histogram["10_to_20"] == 1
    assert result.duration_histogram["20_to_60"] == 1


@pytest.mark.req("FR-4.4")
def test_a_live_stream_is_in_no_bucket_and_is_reported_as_excluded() -> None:
    result = metrics(likes=liked(1, 2), videos=[video(1, seconds=0), video(2, seconds=120)])
    assert sum(result.duration_histogram.values()) == 1
    assert result.excluded_videos == 1


@pytest.mark.req("FR-4.4")
def test_a_deleted_or_private_liked_video_is_excluded() -> None:
    result = metrics(likes=liked(1, 2, 3), videos=[video(1), video(2, public=False)])
    assert sum(result.duration_histogram.values()) == 1
    assert result.excluded_videos == 2  # 2 is private, 3 was not returned at all


@pytest.mark.req("FR-4.4")
def test_every_bucket_is_present_even_when_empty() -> None:
    assert set(metrics().duration_histogram) == {
        "under_5",
        "5_to_10",
        "10_to_20",
        "20_to_60",
        "60_plus",
    }


# --------------------------------------------------------------------------- FR-4.5, FR-4.6


@pytest.mark.req("FR-4.5")
def test_periods_that_overlap_are_rejected() -> None:
    a = Period(date(2026, 1, 1), date(2026, 6, 30))
    for other in (Period(date(2026, 6, 30), date(2026, 8, 1)), Period(date(2025, 1, 1), a.end)):
        with pytest.raises(YtIntelError) as caught:
            check_periods(a, other)
        assert caught.value.code is ErrorCode.INVALID_INPUT


@pytest.mark.req("FR-4.5")
def test_periods_that_touch_without_overlapping_are_accepted() -> None:
    check_periods(
        Period(date(2026, 1, 1), date(2026, 6, 30)), Period(date(2026, 7, 1), date(2026, 12, 31))
    )


@pytest.mark.req("FR-4.1", "FR-4.5")
@pytest.mark.parametrize("which", ["period", "compare"])
def test_a_period_that_ends_before_it_starts_is_rejected(which: str) -> None:
    good, reversed_ = (
        Period(date(2026, 1, 1), date(2026, 2, 1)),
        Period(date(2026, 5, 1), date(2026, 4, 1)),
    )
    with pytest.raises(YtIntelError) as caught:
        check_periods(*((reversed_, good) if which == "period" else (good, reversed_)))
    assert caught.value.code is ErrorCode.INVALID_INPUT


@pytest.mark.req("FR-4.6")
def test_an_empty_period_has_every_field_with_zeros() -> None:
    result = metrics(Period(date(2026, 1, 1), date(2026, 3, 31)))
    assert result.top_channels == () and result.top_categories == ()
    assert [(m.liked, m.new_subscriptions) for m in result.monthly_trend] == [(0, 0)] * 3
    assert sum(result.duration_histogram.values()) == 0
    assert result.excluded_videos == 0


@pytest.mark.req("FR-4.1")
def test_the_default_period_is_twelve_calendar_months_ending_today() -> None:
    period = default_period(date(2026, 12, 1))
    assert (period.start, period.end) == (date(2026, 1, 1), date(2026, 12, 1))
    assert len(months_in(period)) == 12
    early = default_period(date(2026, 3, 15))
    assert early.start == date(2025, 4, 1) and len(months_in(early)) == 12


# --------------------------------------------------------------------------- dates


@pytest.mark.req("FR-4.3")
def test_both_end_days_are_inside_the_period_and_the_next_day_is_not() -> None:
    period = Period(date(2026, 6, 1), date(2026, 6, 30))
    assert in_period(datetime(2026, 6, 1, 0, 0, tzinfo=UTC), period)
    assert in_period(datetime(2026, 6, 30, 23, 59, 59, tzinfo=UTC), period)
    assert not in_period(datetime(2026, 7, 1, 0, 0, tzinfo=UTC), period)
    assert not in_period(datetime(2026, 5, 31, 23, 59, 59, tzinfo=UTC), period)


@pytest.mark.req("FR-4.3")
def test_a_time_with_an_offset_is_read_as_its_utc_day() -> None:
    ist = timezone(timedelta(hours=5, minutes=30))
    late_night = datetime(2026, 7, 1, 2, 0, tzinfo=ist)  # still 30 June in UTC
    assert in_period(late_night, Period(date(2026, 6, 30), date(2026, 6, 30)))


@pytest.mark.req("FR-4.1")
def test_video_ids_in_gives_the_distinct_ids_added_in_the_period_in_order() -> None:
    inside = liked(3, 1, 3, day=date(2026, 6, 1))
    outside = liked(9, day=date(2025, 6, 1))
    assert video_ids_in(YEAR, inside, outside) == [vid(1), vid(3)]


# --------------------------------------------------------------------------- period length


@pytest.mark.req("FR-4.5", "SEC-2")
def test_the_longest_allowed_period_is_accepted_and_one_month_more_is_not() -> None:
    longest = Period(date(2024, 1, 1), date(2026, 12, 31))  # 36 months
    assert month_count(longest) == MAX_PERIOD_MONTHS
    check_periods(longest, None)
    with pytest.raises(YtIntelError) as caught:
        check_periods(Period(date(2023, 12, 31), date(2026, 12, 31)), None)  # 37 months
    assert caught.value.code is ErrorCode.INVALID_INPUT
    assert caught.value.case == "period_too_long"
    assert "36" in str(caught.value.details["accepted"])


@pytest.mark.req("FR-4.5", "SEC-2")
def test_the_whole_calendar_is_rejected_before_any_month_list_is_built() -> None:
    forever = Period(date(1, 1, 1), date(9999, 12, 31))
    with pytest.raises(YtIntelError) as caught:
        check_periods(forever, None)
    assert caught.value.case == "period_too_long"
    with pytest.raises(YtIntelError) as caught:
        check_periods(Period(date(2026, 1, 1), date(2026, 3, 1)), forever)
    assert caught.value.case == "compare_period_too_long"


@pytest.mark.req("FR-4.5")
def test_an_overlap_error_explains_that_compare_period_alone_uses_the_last_12_months() -> None:
    with pytest.raises(YtIntelError) as caught:
        check_periods(
            Period(date(2026, 1, 1), date(2026, 6, 30)), Period(date(2026, 6, 1), date(2026, 7, 1))
        )
    assert caught.value.case == "periods_overlap"
    assert "also give period" in str(caught.value.details["accepted"])
