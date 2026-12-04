"""recommend_videos: videos the user has not liked, ranked against their own taste (FR-3).

Order of work, every step before the next:

1. Validate `limit` (SEC-2). A bad input costs 0 API calls.
2. Reserve the worst case (AUTH-7), then read the liked list first. A user who has not
   signed in fails here with AUTH_REQUIRED, before any other data call (FR-3.1).
3. Read playlists and subscriptions. Fewer than 10 items in all: return InsufficientData
   and stop, before fetching any video (FR-3.6).
4. Fetch the user's videos and channels with cacheable=False (DATA-2, DATA-3).
5. Up to 3 searches from the profile's top terms (FR-3.3). Liked and playlist videos are
   dropped before they are looked up (FR-3.5).
6. One videos.list pass for the candidates, then rank (FR-3.4).
"""

from __future__ import annotations

from dataclasses import replace

from ytintel.domain import cost_model
from ytintel.domain.errors import ErrorCode, YtIntelError
from ytintel.domain.models import ActivityItem, ChannelId, VideoId
from ytintel.domain.recommender import (
    MIN_ITEMS,
    InsufficientData,
    Recommendations,
    candidate_queries,
    profile_terms,
    rank_recommendations,
    user_docs,
)
from ytintel.ports.clock import Clock
from ytintel.ports.quota import QuotaLedger
from ytintel.ports.youtube import YouTubeProvider
from ytintel.services.preflight import reserved

TOOL = "recommend_videos"
DEFAULT_LIMIT = 10
MAX_LIMIT = 50


def _distinct(items: list[ActivityItem]) -> list[VideoId]:
    return list(dict.fromkeys(item.video_id for item in items))


def run(
    *,
    limit: int = DEFAULT_LIMIT,
    provider: YouTubeProvider,
    ledger: QuotaLedger,
    clock: Clock,
) -> Recommendations | InsufficientData:
    if not 1 <= limit <= MAX_LIMIT:
        raise YtIntelError(ErrorCode.INVALID_INPUT, case="limit")

    with reserved(ledger, clock, cost_model.recommend(), TOOL):
        liked = provider.liked_videos()
        playlist_items: list[ActivityItem] = []
        for playlist in provider.my_playlists()[: cost_model.MAX_PLAYLISTS_READ]:
            try:
                playlist_items += provider.playlist_items(playlist)
            except YtIntelError as err:
                if err.code is not ErrorCode.RESOURCE_UNAVAILABLE:
                    raise
                # deleted since my_playlists(): nothing of it to count
        subscriptions = provider.subscriptions()

        count = len(liked) + len(playlist_items) + len(subscriptions)
        if count < MIN_ITEMS:
            return InsufficientData(count)

        liked_ids = _distinct(liked)
        playlist_ids = _distinct(playlist_items)
        own = list(dict.fromkeys([*liked_ids, *playlist_ids]))
        by_id = {v.id: v for v in provider.get_videos(own, cacheable=False)}
        channel_ids = list(dict.fromkeys(ChannelId(s.channel_id) for s in subscriptions))
        channels = provider.get_channels(channel_ids, cacheable=False)

        liked_set = set(liked_ids)
        docs = user_docs(
            [by_id[i] for i in liked_ids if i in by_id],
            [by_id[i] for i in playlist_ids if i in by_id and i not in liked_set],
            channels,
        )
        terms = profile_terms(docs)
        if not terms:  # every item was deleted or has no usable text
            return InsufficientData(count)

        skip = set(own)
        pool: dict[VideoId, None] = {}
        for query in candidate_queries(terms):
            pool.update(dict.fromkeys(provider.search_videos(query.text, max_results=50)))
        before = len(pool)
        fresh = [i for i in pool if i not in skip]
        candidates = provider.get_videos(fresh) if fresh else []
        result = rank_recommendations(docs, candidates, skip, limit)

    # Already liked or in a playlist, or no longer returned by videos.list: all excluded.
    missing = (before - len(fresh)) + (len(fresh) - len(candidates))
    return replace(result, excluded_count=result.excluded_count + missing, activity_count=count)
