"""What each API method and each workflow costs (SRS 3.3, AUTH-7, TQ-6, BR-6).

One table for method costs, one function per workflow. Estimates are upper bounds: we
refuse a request rather than run out of quota halfway through it.

The page caps below bound how much user data one call reads. The Google provider enforces
them, and the estimates are computed from them, so the two cannot drift apart.
"""

from __future__ import annotations

from ytintel.domain.models import CostEstimate, QuotaBucket

SEARCH_LIMIT = 100  # search.list calls per day (C-2)
UNIT_LIMIT = 10_000  # units per day for everything else (C-2)

METHOD_COSTS: dict[str, tuple[QuotaBucket, int]] = {
    "search.list": (QuotaBucket.SEARCH, 1),
    "videos.list": (QuotaBucket.UNITS, 1),
    "channels.list": (QuotaBucket.UNITS, 1),
    "playlists.list": (QuotaBucket.UNITS, 1),
    "playlistItems.list": (QuotaBucket.UNITS, 1),
    "subscriptions.list": (QuotaBucket.UNITS, 1),
    "videoCategories.list": (QuotaBucket.UNITS, 1),
    "playlists.insert": (QuotaBucket.UNITS, 50),
    "playlistItems.insert": (QuotaBucket.UNITS, 50),
}

PAGE_SIZE = 50  # the most items one list call returns, and the most IDs it accepts
MAX_SEARCHES_PER_REQUEST = 3  # FR-1.2, FR-2.2, FR-3.3, FR-5.10

# Caps on user data, in pages of PAGE_SIZE items.
MAX_LIKED_PAGES = 4
MAX_SUBSCRIPTION_PAGES = 4
MAX_PLAYLIST_PAGES = 1  # pages of the user's list of playlists
MAX_PLAYLISTS_READ = 5
MAX_PAGES_PER_PLAYLIST = 1

PLAYLIST_WRITE_COST = 50


def _batches(items: int) -> int:
    return -(-items // PAGE_SIZE)


# Reading all user activity once: the liked list's ID, its pages, the playlists, their
# items and the subscriptions.
_ACTIVITY_UNITS = (
    1
    + MAX_LIKED_PAGES
    + MAX_PLAYLIST_PAGES
    + MAX_PLAYLISTS_READ * MAX_PAGES_PER_PLAYLIST
    + MAX_SUBSCRIPTION_PAGES
)
_ACTIVITY_VIDEOS = PAGE_SIZE * (MAX_LIKED_PAGES + MAX_PLAYLISTS_READ * MAX_PAGES_PER_PLAYLIST)
_ACTIVITY_CHANNELS = PAGE_SIZE * MAX_SUBSCRIPTION_PAGES


def similar_videos() -> CostEstimate:
    """Seed lookup, 3 searches, up to 150 candidates in batches of 50 (PERF-2: <= 10 units)."""
    return CostEstimate(searches=MAX_SEARCHES_PER_REQUEST, units=5)


def similar_channels() -> CostEstimate:
    """Handle lookup, seed channel, its videos, the candidates' videos and channels."""
    return CostEstimate(searches=MAX_SEARCHES_PER_REQUEST, units=6)


def recommend() -> CostEstimate:
    units = (
        _ACTIVITY_UNITS
        + _batches(_ACTIVITY_VIDEOS)
        + _batches(_ACTIVITY_CHANNELS)
        + MAX_SEARCHES_PER_REQUEST  # videos.list for the candidates, one batch per search
    )
    return CostEstimate(searches=MAX_SEARCHES_PER_REQUEST, units=units)


def engagement() -> CostEstimate:
    units = _ACTIVITY_UNITS + _batches(_ACTIVITY_VIDEOS) + 1  # +1 for category names
    return CostEstimate(searches=0, units=units)


def preview(candidate_ids: int | None = None) -> CostEstimate:
    """With candidate_video_ids there is no search, only one videos.list (ADR-0009)."""
    if candidate_ids is not None:
        return CostEstimate(searches=0, units=_batches(candidate_ids))
    return CostEstimate(searches=MAX_SEARCHES_PER_REQUEST, units=4)


def create_playlist(videos: int) -> CostEstimate:
    """1 channel check + 50 for the playlist + 50 per video (team decision 2026-11-27)."""
    if videos < 0:
        raise ValueError("videos must not be negative")
    return CostEstimate(searches=0, units=1 + PLAYLIST_WRITE_COST * (1 + videos))


def quota_status() -> CostEstimate:
    return CostEstimate(searches=0, units=0)
