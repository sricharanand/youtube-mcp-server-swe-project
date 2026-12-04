"""Engagement analysis over the user's own activity (FR-4.1 to FR-4.5).

Pure functions. The user's activity is passed in and never stored (DATA-3).

Dates are UTC calendar dates. A period runs from `start` to `end`, both inclusive. The
activity date of a liked video, a playlist video or a subscription is the date YouTube
gives for it (`added_at`, `subscribed_at`); the API has no watch history.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, date, datetime
from typing import TypeGuard

from ytintel.domain.errors import ErrorCode, YtIntelError
from ytintel.domain.models import (
    ActivityItem,
    CategoryCount,
    CategoryId,
    ChannelCount,
    ChannelId,
    DurationBucket,
    EngagementMetrics,
    MonthCount,
    Period,
    Subscription,
    Untrusted,
    Video,
    VideoId,
)

TOP_CHANNELS = 10  # FR-4.1
TOP_CATEGORIES = 5  # FR-4.2
DEFAULT_MONTHS = 12  # FR-4.1
MAX_PERIOD_MONTHS = 36  # longest period one request may ask for (bounds the monthly trend)

# FR-4.4: upper bounds in seconds, exclusive. 4:59 is under 5 minutes, 5:00 is not.
_BUCKETS: tuple[tuple[DurationBucket, int | None], ...] = (
    ("under_5", 300),
    ("5_to_10", 600),
    ("10_to_20", 1200),
    ("20_to_60", 3600),
    ("60_plus", None),
)
UNKNOWN_CATEGORY = "Unknown"


# --------------------------------------------------------------------------- periods


def _month_start(day: date, months_back: int) -> date:
    index = day.year * 12 + (day.month - 1) - months_back
    return date(index // 12, index % 12 + 1, 1)


def default_period(today: date) -> Period:
    """The last 12 calendar months, this month included: 12 monthly entries (FR-4.1, FR-4.3)."""
    return Period(_month_start(today, DEFAULT_MONTHS - 1), today)


def _invalid(case: str, accepted: str | None = None) -> YtIntelError:
    details = {"accepted": accepted} if accepted else None
    return YtIntelError(ErrorCode.INVALID_INPUT, case=case, details=details)


_TOO_LONG = f"a period of at most {MAX_PERIOD_MONTHS} months"
_NO_OVERLAP = (
    "two periods that do not overlap. With only compare_period, it is compared with the last "
    "12 months, so also give period when comparing a recent month"
)


def month_count(period: Period) -> int:
    """How many calendar months the period touches, without building the list."""
    return (period.end.year - period.start.year) * 12 + period.end.month - period.start.month + 1


def check_periods(period: Period, other: Period | None) -> None:
    """Reject a reversed, over-long or overlapping period before any API call (FR-4.5)."""
    if period.start > period.end:
        raise _invalid("period")
    if month_count(period) > MAX_PERIOD_MONTHS:
        raise _invalid("period_too_long", _TOO_LONG)
    if other is None:
        return
    if other.start > other.end:
        raise _invalid("compare_period")
    if month_count(other) > MAX_PERIOD_MONTHS:
        raise _invalid("compare_period_too_long", _TOO_LONG)
    if period.start <= other.end and other.start <= period.end:
        raise _invalid("periods_overlap", _NO_OVERLAP)


def _day(moment: datetime) -> date:
    return moment.astimezone(UTC).date()


def in_period(moment: datetime, period: Period) -> bool:
    return period.start <= _day(moment) <= period.end


def months_in(period: Period) -> list[str]:
    """Every calendar month the period touches, as YYYY-MM (FR-4.3 AC-2)."""
    months: list[str] = []
    year, month = period.start.year, period.start.month
    while (year, month) <= (period.end.year, period.end.month):
        months.append(f"{year:04d}-{month:02d}")
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return months


def video_ids_in(period: Period, *groups: Iterable[ActivityItem]) -> list[VideoId]:
    """Distinct video IDs added in the period, in a fixed order, so a service fetches only these."""
    found = {
        item.video_id for group in groups for item in group if in_period(item.added_at, period)
    }
    return sorted(found)


# --------------------------------------------------------------------------- metrics


def _bucket(seconds: int) -> DurationBucket:
    for name, limit in _BUCKETS:
        if limit is None or seconds < limit:
            return name
    raise AssertionError("the last bucket has no limit")  # pragma: no cover


def _usable(video: Video | None) -> TypeGuard[Video]:
    return video is not None and video.is_public


def compute_metrics(
    period: Period,
    *,
    liked: Sequence[ActivityItem],
    playlist_items: Sequence[ActivityItem],
    subscriptions: Sequence[Subscription],
    videos: Mapping[VideoId, Video],
    categories: Mapping[CategoryId, str],
) -> EngagementMetrics:
    """FR-4.1 to FR-4.4 for one period. An empty period gives empty lists and zeros."""
    liked_in = sorted({i.video_id for i in liked if in_period(i.added_at, period)})
    playlist_in = {i.video_id for i in playlist_items if in_period(i.added_at, period)}
    # A video that is both liked and in a playlist is one video (FR-4.1 AC-2).
    distinct = sorted({*liked_in, *playlist_in})

    channel_videos: Counter[ChannelId] = Counter()
    channel_title: dict[ChannelId, Untrusted] = {}
    category_videos: Counter[CategoryId] = Counter()
    for video_id in distinct:
        video = videos.get(video_id)
        if not _usable(video):
            continue  # deleted or private: YouTube gave us nothing to count
        channel_videos[video.channel_id] += 1
        channel_title.setdefault(video.channel_id, video.channel_title)
        category_videos[video.category_id] += 1

    top_channels = tuple(
        ChannelCount(channel_id, channel_title[channel_id], count)
        for channel_id, count in sorted(channel_videos.items(), key=lambda kv: (-kv[1], kv[0]))[
            :TOP_CHANNELS
        ]
    )
    top_categories = tuple(
        CategoryCount(category_id, categories.get(category_id, UNKNOWN_CATEGORY), count)
        for category_id, count in sorted(category_videos.items(), key=lambda kv: (-kv[1], kv[0]))[
            :TOP_CATEGORIES
        ]
    )

    liked_months = Counter(
        _day(i.added_at).strftime("%Y-%m") for i in liked if in_period(i.added_at, period)
    )
    new_subscriptions = Counter(
        _day(s.subscribed_at).strftime("%Y-%m")
        for s in subscriptions
        if in_period(s.subscribed_at, period)
    )
    monthly = tuple(
        MonthCount(month, liked_months[month], new_subscriptions[month])
        for month in months_in(period)
    )

    histogram: dict[DurationBucket, int] = {name: 0 for name, _ in _BUCKETS}
    excluded = 0
    for video_id in liked_in:
        video = videos.get(video_id)
        # A live stream reports P0D, so it has no length to put in a bucket (FR-4.4 AC-2).
        if not _usable(video) or video.duration_seconds <= 0:
            excluded += 1
        else:
            histogram[_bucket(video.duration_seconds)] += 1

    return EngagementMetrics(
        period=period,
        top_channels=top_channels,
        top_categories=top_categories,
        monthly_trend=monthly,
        duration_histogram=histogram,
        excluded_videos=excluded,
    )


__all__ = [
    "DEFAULT_MONTHS",
    "TOP_CATEGORIES",
    "TOP_CHANNELS",
    "check_periods",
    "compute_metrics",
    "default_period",
    "in_period",
    "months_in",
    "video_ids_in",
]
