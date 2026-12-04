"""find_similar_channels: rank channels similar to a seed channel (FR-2.1 to FR-2.6).

Order of work, every step before the next:

1. Validate the seed reference and `limit` (SEC-2). A bad input costs 0 API calls.
2. Reserve the worst case, 3 searches and 6 units (AUTH-7).
3. Resolve the seed (handle or legacy username -> ID) and fetch it. Missing or deleted ->
   RESOURCE_UNAVAILABLE (FR-2.6).
4. One search restricted to the seed channel finds its own videos; one lookup reads their
   tags and categories.
5. Up to two more searches, from the seed's keywords and those tags, find candidate videos
   (FR-2.2). At most one page of them is looked up, so the pool costs one videos.list.
6. Group the candidate videos by channel, look the channels up once, and rank (FR-2.3).

The seed's videos come from a search, not from its uploads playlist: the provider reads
playlists only with the user's sign-in, and this tool must work without one (AUTH-5).
"""

from __future__ import annotations

import re
from dataclasses import replace
from itertools import zip_longest

from ytintel.domain import cost_model
from ytintel.domain.channel_scoring import (
    SimilarChannels,
    candidate_queries,
    rank_channels,
    seed_video_query,
)
from ytintel.domain.errors import ErrorCode, YtIntelError
from ytintel.domain.ids import ChannelRef
from ytintel.domain.models import Channel, ChannelId, Video, VideoId
from ytintel.domain.video_scoring import is_excluded
from ytintel.ports.clock import Clock
from ytintel.ports.quota import QuotaLedger
from ytintel.ports.youtube import YouTubeProvider
from ytintel.services.preflight import reserved

TOOL = "find_similar_channels"
DEFAULT_LIMIT = 10  # FR-2.4
MAX_LIMIT = 50  # FR-2.4
_CHANNEL_ID = re.compile(r"UC[A-Za-z0-9_-]{22}")


def _invalid(case: str) -> YtIntelError:
    return YtIntelError(ErrorCode.INVALID_INPUT, case=case)


def _validate(seed_ref: ChannelRef, limit: int) -> None:
    if not 1 <= limit <= MAX_LIMIT:
        raise _invalid("limit")
    if seed_ref.kind == "id":
        if not _CHANNEL_ID.fullmatch(seed_ref.value):
            raise _invalid("channel_id")
    elif seed_ref.kind in ("handle", "username"):
        if not seed_ref.value.strip():
            raise _invalid("channel_ref")
    else:
        raise _invalid("channel_ref")


def _unavailable() -> YtIntelError:
    return YtIntelError(ErrorCode.RESOURCE_UNAVAILABLE, case="seed")


def _resolve_seed(seed_ref: ChannelRef, provider: YouTubeProvider) -> Channel:
    if seed_ref.kind == "id":
        channel_id: ChannelId | None = ChannelId(seed_ref.value)
    elif seed_ref.kind == "handle":
        channel_id = provider.resolve_handle(seed_ref.value)
    else:
        channel_id = provider.resolve_username(seed_ref.value)
    if channel_id is None:
        raise _unavailable()
    found = provider.get_channels([channel_id])
    if not found:
        raise _unavailable()
    return found[0]


def _seed_videos(seed: Channel, provider: YouTubeProvider) -> list[Video]:
    query = seed_video_query(seed)
    if query is None:
        return []
    ids = list(
        dict.fromkeys(provider.search_videos(query.text, max_results=50, channel_id=seed.id))
    )
    videos = provider.get_videos(ids[: cost_model.PAGE_SIZE]) if ids else []
    return [v for v in videos if v.channel_id == seed.id and not is_excluded(v)]


def _candidate_video_ids(
    seed: Channel, seed_videos: list[Video], provider: YouTubeProvider
) -> list[VideoId]:
    seen = {video.id for video in seed_videos}
    results = [
        provider.search_videos(query.text, max_results=50)
        for query in candidate_queries(seed, seed_videos)
    ]
    ids: list[VideoId] = []
    for row in zip_longest(*results):  # take turns, so each query gets a fair share of the page
        for video_id in row:
            if video_id is not None and video_id not in seen:
                seen.add(video_id)
                ids.append(video_id)
    return ids[: cost_model.PAGE_SIZE]


def _group_by_channel(videos: list[Video], seed_id: ChannelId) -> dict[ChannelId, list[Video]]:
    grouped: dict[ChannelId, list[Video]] = {}
    for video in videos:
        if video.channel_id != seed_id and not is_excluded(video):
            grouped.setdefault(video.channel_id, []).append(video)
    return grouped


def run(
    seed_ref: ChannelRef,
    *,
    limit: int = DEFAULT_LIMIT,
    provider: YouTubeProvider,
    ledger: QuotaLedger,
    clock: Clock,
) -> SimilarChannels:
    _validate(seed_ref, limit)

    with reserved(ledger, clock, cost_model.similar_channels(), TOOL):
        seed = _resolve_seed(seed_ref, provider)
        seed_videos = _seed_videos(seed, provider)
        video_ids = _candidate_video_ids(seed, seed_videos, provider)
        videos = provider.get_videos(video_ids) if video_ids else []
        grouped = _group_by_channel(videos, seed.id)
        channels = provider.get_channels(list(grouped)) if grouped else []
        result = rank_channels(
            seed, seed_videos, [(c, grouped[c.id]) for c in channels if c.id in grouped], limit
        )

    # A channel with videos in the pool that YouTube no longer returns is unavailable.
    missing = len(grouped) - len(channels)
    return replace(result, excluded_count=result.excluded_count + missing, seed=seed)
