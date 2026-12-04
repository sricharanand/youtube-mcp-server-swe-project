"""find_similar_videos: rank videos similar to a seed video (FR-1.1 to FR-1.7).

Order of work, every step before the next:

1. Validate the seed ID and `limit` (SEC-2). A bad input costs 0 API calls.
2. Reserve the worst case, 3 searches and 4 units (AUTH-7).
3. Fetch the seed. Missing or not public -> RESOURCE_UNAVAILABLE (FR-1.6).
4. Up to 3 searches from the seed's own words (FR-1.2), IDs merged without duplicates.
5. One videos.list pass for the candidates. IDs YouTube did not return count as excluded.
6. Score and rank (FR-1.3), top `limit`, ties broken by video ID (deterministic).
"""

from __future__ import annotations

import re
from dataclasses import replace

from ytintel.domain import cost_model
from ytintel.domain.errors import ErrorCode, YtIntelError
from ytintel.domain.models import VideoId
from ytintel.domain.video_scoring import SimilarVideos, build_queries, rank_similar
from ytintel.ports.clock import Clock
from ytintel.ports.quota import QuotaLedger
from ytintel.ports.youtube import YouTubeProvider
from ytintel.services.preflight import reserved

TOOL = "find_similar_videos"
DEFAULT_LIMIT = 10  # FR-1.4
MAX_LIMIT = 50  # FR-1.4
_BARE_ID = re.compile(r"[A-Za-z0-9_-]{11}")


def _invalid(case: str) -> YtIntelError:
    return YtIntelError(ErrorCode.INVALID_INPUT, case=case)


def run(
    video_id: VideoId,
    *,
    limit: int = DEFAULT_LIMIT,
    provider: YouTubeProvider,
    ledger: QuotaLedger,
    clock: Clock,
) -> SimilarVideos:
    if not _BARE_ID.fullmatch(video_id):
        raise _invalid("video_id")
    if not 1 <= limit <= MAX_LIMIT:
        raise _invalid("limit")

    with reserved(ledger, clock, cost_model.similar_videos(), TOOL):
        seeds = provider.get_videos([video_id])
        if not seeds or not seeds[0].is_public:
            raise YtIntelError(ErrorCode.RESOURCE_UNAVAILABLE, case="seed")
        seed = seeds[0]

        pool: dict[VideoId, None] = {}
        for query in build_queries(seed):
            found = provider.search_videos(query.text, max_results=50, channel_id=query.channel_id)
            pool.update(dict.fromkeys(found))
        pool.pop(seed.id, None)  # the seed is never a result (FR-1.5); no need to look it up

        ids = list(pool)
        candidates = provider.get_videos(ids) if ids else []
        result = rank_similar(seed, candidates, limit)

    # Deleted or private IDs are simply absent from videos.list; they are excluded too.
    missing = len(ids) - len(candidates)
    return replace(result, excluded_count=result.excluded_count + missing, seed=seed)
