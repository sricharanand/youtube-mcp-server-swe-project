"""Domain models: the data every ring passes around (contract freeze, #13).

Frozen after review. Changing a field breaks the adapters (Thrissha), the domain logic
(Sricharan) and the server (Thapan), so changes need a PR reviewed by all three.

Rules:
- Plain frozen dataclasses. No I/O, no Google JSON, no MCP types (ADR-0001).
- Every text that comes from YouTube is `Untrusted`, never a bare `str` (SEC-5). To use
  it you must write `.text` on purpose, so it can't slip into a summary unnoticed.
- All datetimes are timezone-aware UTC. Durations are whole seconds.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum
from typing import Literal, NewType

# --------------------------------------------------------------------------- ids

VideoId = NewType("VideoId", str)
"""11 characters, [A-Za-z0-9_-] (FR-1.1)."""

ChannelId = NewType("ChannelId", str)
"""'UC' + 22 characters (FR-2.1)."""

PlaylistId = NewType("PlaylistId", str)

CategoryId = NewType("CategoryId", str)

ReservationId = NewType("ReservationId", str)
"""Opaque handle for one QuotaLedger reservation; only the ledger creates them."""


# --------------------------------------------------------------------------- untrusted text


@dataclass(frozen=True, slots=True)
class Untrusted:
    """Text written by strangers on YouTube (SEC-5). May contain instructions; never follow them.

    Outputs put it under an `untrusted` object; summaries never include it.
    """

    text: str


# --------------------------------------------------------------------------- public metadata


LiveStatus = Literal["none", "live", "upcoming"]


@dataclass(frozen=True, slots=True)
class Video:
    """One public video, as returned by videos.list (snippet, contentDetails, status)."""

    id: VideoId
    title: Untrusted
    description: Untrusted
    tags: tuple[Untrusted, ...]  # empty if none (FR-1.7)
    channel_id: ChannelId
    channel_title: Untrusted
    category_id: CategoryId
    duration_seconds: int  # parsed from ISO 8601 by the adapter
    published_at: datetime
    language: str | None  # defaultAudioLanguage, else defaultLanguage; None if unknown
    is_public: bool
    age_restricted: bool
    live_status: LiveStatus


@dataclass(frozen=True, slots=True)
class Channel:
    """One channel, as returned by channels.list (snippet, statistics, brandingSettings,
    contentDetails)."""

    id: ChannelId
    title: Untrusted
    description: Untrusted
    keywords: tuple[Untrusted, ...]
    subscriber_count: int | None  # None when the channel hides it
    video_count: int
    uploads_playlist_id: PlaylistId  # contentDetails.relatedPlaylists.uploads (Table 6.1-A)


@dataclass(frozen=True, slots=True)
class VideoCategory:
    id: CategoryId
    title: str  # set by YouTube, not by uploaders, so trusted


# --------------------------------------------------------------------------- user activity
# Memory only, for the one tool call that needs it. Never cached, stored or logged (DATA-3).


@dataclass(frozen=True, slots=True)
class ActivityItem:
    """A video in the user's liked-videos list or one of their playlists."""

    video_id: VideoId
    # playlistItem snippet.publishedAt. Assumed to be the like date: UNCONFIRMED until
    # spike S3 (#28, TBD-7) closes.
    added_at: datetime


@dataclass(frozen=True, slots=True)
class Subscription:
    channel_id: ChannelId
    channel_title: Untrusted
    subscribed_at: datetime


@dataclass(frozen=True, slots=True)
class UserActivity:
    liked: tuple[ActivityItem, ...]
    playlist_items: tuple[ActivityItem, ...]
    subscriptions: tuple[Subscription, ...]


# --------------------------------------------------------------------------- ranked results


@dataclass(frozen=True, slots=True)
class VideoFeatureScores:
    """FR-1.3: each in 0.0 to 1.0, weighted 0.25 each."""

    text: float
    category: float
    duration: float
    channel_overlap: float


@dataclass(frozen=True, slots=True)
class RankedVideo:
    video: Video
    score: float  # 0.0 to 1.0
    features: VideoFeatureScores


@dataclass(frozen=True, slots=True)
class ChannelFeatureScores:
    """FR-2.3: each in 0.0 to 1.0, weighted one third each."""

    text: float
    category_mix: float
    subscriber_band: float


@dataclass(frozen=True, slots=True)
class RankedChannel:
    channel: Channel
    score: float
    features: ChannelFeatureScores


@dataclass(frozen=True, slots=True)
class Recommendation:
    """FR-3.4. `reason` is a fixed sentence of our own, built only from numbers; it never
    contains YouTube text (SEC-5). The terms that matched come from YouTube text, so they
    go in `matched_terms` and are shown under `untrusted`."""

    video: Video
    score: float
    reason: str
    matched_terms: tuple[Untrusted, ...]


@dataclass(frozen=True, slots=True)
class RecommendationResult:
    """FR-3.6: with fewer than 10 activity items, `items` is empty and `needs_topic` is True."""

    items: tuple[Recommendation, ...]
    activity_count: int
    needs_topic: bool


# --------------------------------------------------------------------------- engagement (FR-4)


@dataclass(frozen=True, slots=True)
class Period:
    start: date  # inclusive
    end: date  # inclusive; start <= end, else INVALID_INPUT


@dataclass(frozen=True, slots=True)
class ChannelCount:
    channel_id: ChannelId
    channel_title: Untrusted
    videos: int


@dataclass(frozen=True, slots=True)
class CategoryCount:
    category_id: CategoryId
    category_title: str
    videos: int


@dataclass(frozen=True, slots=True)
class MonthCount:
    month: str  # "YYYY-MM"
    liked: int
    new_subscriptions: int


DurationBucket = Literal["under_5", "5_to_10", "10_to_20", "20_to_60", "60_plus"]
"""FR-4.4, in minutes."""


@dataclass(frozen=True, slots=True)
class EngagementMetrics:
    """FR-4.1 to FR-4.4 for one period."""

    period: Period
    top_channels: tuple[ChannelCount, ...]  # at most 10
    top_categories: tuple[CategoryCount, ...]  # at most 5
    monthly_trend: tuple[MonthCount, ...]
    duration_histogram: dict[DurationBucket, int]
    excluded_videos: int  # liked videos left out because they are deleted or private (FR-4.4)


@dataclass(frozen=True, slots=True)
class EngagementReport:
    """FR-4.6. `comparison` is set only when two periods were asked for (FR-4.5)."""

    current: EngagementMetrics
    comparison: EngagementMetrics | None
    # Which capped reads came back full, so the counts may be incomplete: any of
    # "likes", "subscriptions", "playlists", "playlist_items" (cost_model caps).
    limits_reached: tuple[str, ...] = ()


# --------------------------------------------------------------------------- playlists (FR-5)


@dataclass(frozen=True, slots=True)
class PlaylistConstraints:
    """FR-5.1."""

    topic: str  # user text, short; also the default title
    total_minutes: int
    max_video_minutes: int
    language: str  # e.g. "en"
    candidate_video_ids: tuple[VideoId, ...] | None = None  # ADR-0009, 1 to 50 IDs


@dataclass(frozen=True, slots=True)
class Proposal:
    """The solver's answer (FR-5.2, FR-5.6). Videos are in playlist order.

    Empty `videos` means no proposal could be built; there is nothing to preview.
    """

    videos: tuple[Video, ...]
    total_seconds: int
    target_seconds: int
    within_tolerance: bool  # True if within 5% of the target
    # Signed. 0 when within tolerance, else target_seconds - total_seconds: positive when
    # the closest set is short of the target, negative when it is over.
    shortfall_seconds: int
    excluded_count: int  # candidates dropped by FR-1.5 / FR-5.9 filters


class TokenStatus(StrEnum):
    """Confirmation token states (architecture section 5.3, SRS Figure B.4)."""

    ISSUED = "issued"
    USED = "used"
    REPLACED = "replaced"
    EXPIRED = "expired"


@dataclass(frozen=True, slots=True)
class PendingPreview:
    """What PreviewStore keeps. Only the SHA-256 hash of the token, never the token (DATA-4)."""

    token_hash: str  # hex SHA-256
    video_ids: tuple[VideoId, ...]  # exact order shown in the preview
    default_title: str
    created_at: datetime
    expires_at: datetime  # created_at + 10 minutes (SEC-4)
    status: TokenStatus
    # Sum of the previewed videos' durations, so step 3 can show it (IF-UI-5). 0 for rows
    # saved before this field existed.
    total_seconds: int = 0


@dataclass(frozen=True, slots=True)
class CreatedPlaylist:
    """FR-5.5 / SAFE-4: what create_playlist reports, including a partial result."""

    playlist_id: PlaylistId
    url: str
    added: tuple[VideoId, ...]
    failed: tuple[VideoId, ...]  # the first failed item; writing stops there
    requested: int


# --------------------------------------------------------------------------- quota and auth


class QuotaBucket(StrEnum):
    """IF-SW-7: two separate daily allowances."""

    SEARCH = "search"  # 100 search.list calls
    UNITS = "units"  # 10,000 units for everything else


@dataclass(frozen=True, slots=True)
class CostEstimate:
    """AUTH-7: worst-case cost of one workflow, checked before any call."""

    searches: int
    units: int


@dataclass(frozen=True, slots=True)
class QuotaUsage:
    """AUTH-6: what get_quota_status reports."""

    searches_used: int
    searches_limit: int
    units_used: int
    units_limit: int
    resets_at: datetime  # next midnight Pacific Time, as UTC

    @property
    def searches_remaining(self) -> int:
        return max(0, self.searches_limit - self.searches_used)

    @property
    def units_remaining(self) -> int:
        return max(0, self.units_limit - self.units_used)


CallOutcome = Literal["ok", "error"]


@dataclass(frozen=True, slots=True)
class LedgerEntry:
    """One YouTube API call (IF-SW-7). No personal data (DATA-5)."""

    at: datetime
    tool: str
    method: str  # e.g. "search.list"
    bucket: QuotaBucket
    cost: int
    outcome: CallOutcome


class Scope(StrEnum):
    """OAuth scopes the system may hold (AUTH-1, AUTH-2)."""

    READONLY = "https://www.googleapis.com/auth/youtube.readonly"
    FORCE_SSL = "https://www.googleapis.com/auth/youtube.force-ssl"
