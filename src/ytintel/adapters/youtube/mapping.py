"""Google JSON -> domain models. The only place that knows the API's field names.

Every string a stranger wrote becomes `Untrusted` here (SEC-5). A record missing something
we cannot do without is skipped, like a deleted item.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from ytintel.domain.durations import DurationParseError, parse_iso8601
from ytintel.domain.models import (
    ActivityItem,
    CategoryId,
    Channel,
    ChannelId,
    LiveStatus,
    PlaylistId,
    Subscription,
    Untrusted,
    Video,
    VideoCategory,
    VideoId,
)

Item = Mapping[str, Any]

_KEYWORD = re.compile(r'"([^"]*)"|([^\s"]+)')
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def _time(text: str | None) -> datetime:
    if not text:
        return _EPOCH
    return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(UTC)


def _duration(text: str | None) -> int:
    """0 for live, unknown or unreadable lengths; the filters treat 0 as unplayable."""
    try:
        return parse_iso8601(text or "P0D")
    except DurationParseError:
        return 0


def to_video(item: Item) -> Video | None:
    snippet = item.get("snippet")
    if not item.get("id") or snippet is None:
        return None
    content = item.get("contentDetails", {})
    live = snippet.get("liveBroadcastContent", "none")
    live_status: LiveStatus = live if live in ("live", "upcoming") else "none"
    return Video(
        id=VideoId(item["id"]),
        title=Untrusted(snippet.get("title", "")),
        description=Untrusted(snippet.get("description", "")),
        tags=tuple(Untrusted(t) for t in snippet.get("tags", [])),
        channel_id=ChannelId(snippet.get("channelId", "")),
        channel_title=Untrusted(snippet.get("channelTitle", "")),
        category_id=CategoryId(snippet.get("categoryId", "")),
        duration_seconds=_duration(content.get("duration")),
        published_at=_time(snippet.get("publishedAt")),
        language=snippet.get("defaultAudioLanguage") or snippet.get("defaultLanguage"),
        # If the status is missing, assume the video is not public (FR-1.5).
        is_public=item.get("status", {}).get("privacyStatus") == "public",
        age_restricted=content.get("contentRating", {}).get("ytRating") == "ytAgeRestricted",
        live_status=live_status,
    )


def split_keywords(text: str) -> list[str]:
    """brandingSettings.channel.keywords: space separated, multi-word ones in quotes."""
    return [quoted or bare for quoted, bare in _KEYWORD.findall(text) if quoted or bare]


def to_channel(item: Item) -> Channel | None:
    snippet = item.get("snippet")
    if not item.get("id") or snippet is None:
        return None
    statistics = item.get("statistics", {})
    hidden = statistics.get("hiddenSubscriberCount", False)
    subscribers = statistics.get("subscriberCount")
    keywords = item.get("brandingSettings", {}).get("channel", {}).get("keywords", "")
    related = item.get("contentDetails", {}).get("relatedPlaylists", {})
    # Every channel has an uploads playlist, and its ID is the channel ID with UC -> UU.
    # Fall back to that rule if contentDetails is missing from the response.
    uploads = related.get("uploads") or f"UU{item['id'][2:]}"
    return Channel(
        id=ChannelId(item["id"]),
        title=Untrusted(snippet.get("title", "")),
        description=Untrusted(snippet.get("description", "")),
        keywords=tuple(Untrusted(k) for k in split_keywords(keywords)),
        subscriber_count=None if hidden or subscribers is None else int(subscribers),
        video_count=int(statistics.get("videoCount", 0)),
        uploads_playlist_id=PlaylistId(uploads),
    )


def to_category(item: Item) -> VideoCategory:
    return VideoCategory(CategoryId(item["id"]), item.get("snippet", {}).get("title", ""))


def to_activity(item: Item) -> ActivityItem | None:
    """A playlistItems.list row. publishedAt is when it was added (TBD-7: unconfirmed)."""
    snippet = item.get("snippet", {})
    video_id = snippet.get("resourceId", {}).get("videoId")
    if not video_id:
        return None
    return ActivityItem(VideoId(video_id), _time(snippet.get("publishedAt")))


def to_subscription(item: Item) -> Subscription | None:
    snippet = item.get("snippet", {})
    channel_id = snippet.get("resourceId", {}).get("channelId")
    if not channel_id:
        return None
    return Subscription(
        ChannelId(channel_id),
        Untrusted(snippet.get("title", "")),
        _time(snippet.get("publishedAt")),
    )
