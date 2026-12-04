"""Offline ranking metrics for the evaluation in docs/evaluation.md (standout item #50).

Three ways to order the same candidate pool for one seed video, and the numbers used to
compare them. Pure functions, no I/O. The full score is `video_scoring.rank_similar`; the two
baselines live here so the comparison uses exactly the same exclusion rules.

  a) YouTube's own order for the first search query (the baseline)
  b) text only: TF-IDF cosine between the seed and each candidate
  c) the full four-feature score (not in this module)

Labels are graded 0, 1 or 2 by three raters; the gain of an item is the mean of its labels.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence

from ytintel.domain.models import ChannelId, Video, VideoId
from ytintel.domain.tfidf import build_idf, cosine, vectorize
from ytintel.domain.video_scoring import document_tokens, filter_candidates

__all__ = [
    "K_NDCG",
    "K_PRECISION",
    "RELEVANT_AT",
    "dcg",
    "fleiss_kappa",
    "mean_gain",
    "ndcg_at_k",
    "precision_at_k",
    "rank_by_search_order",
    "rank_by_text",
    "same_channel_share",
]

K_NDCG = 10
K_PRECISION = 5
RELEVANT_AT = 1.0  # an item counts as relevant for Precision@k at a mean label of 1 or more


def dcg(gains: Sequence[float], k: int) -> float:
    """Discounted cumulative gain of the first k gains, in ranked order."""
    return sum(gain / math.log2(position + 2) for position, gain in enumerate(gains[:k]))


def ndcg_at_k(ranked: Sequence[VideoId], gains: Mapping[VideoId, float], k: int = K_NDCG) -> float:
    """DCG of `ranked` divided by the best DCG any order of the labelled pool could reach.

    `gains` holds every labelled item. An item with no label counts as 0. Returns 0.0 when the
    pool has nothing relevant at all, so the result is never NaN.
    """
    best = dcg(sorted(gains.values(), reverse=True), k)
    if best <= 0:
        return 0.0
    return dcg([gains.get(video_id, 0.0) for video_id in ranked], k) / best


def precision_at_k(
    ranked: Sequence[VideoId],
    gains: Mapping[VideoId, float],
    k: int = K_PRECISION,
    relevant_at: float = RELEVANT_AT,
) -> float:
    """Share of the first k positions holding a relevant item. A short list is divided by k."""
    hits = sum(1 for video_id in ranked[:k] if gains.get(video_id, 0.0) >= relevant_at)
    return hits / k


def same_channel_share(seed_channel: ChannelId, ranked_channels: Sequence[ChannelId]) -> float:
    """Share of the results that come from the seed's own channel (low means more diverse)."""
    if not ranked_channels:
        return 0.0
    return sum(1 for channel in ranked_channels if channel == seed_channel) / len(ranked_channels)


def mean_gain(labels: Sequence[int]) -> float:
    return sum(labels) / len(labels)


def fleiss_kappa(
    ratings: Sequence[Sequence[int]], categories: Sequence[int] = (0, 1, 2)
) -> float | None:
    """Agreement between raters beyond chance. One row per item, one label per rater.

    Every row needs the same number of raters, at least 2. Returns None when chance agreement
    is already perfect (everyone gave every item the same label), where kappa is undefined.
    """
    if not ratings:
        raise ValueError("no ratings")
    raters = len(ratings[0])
    if raters < 2 or any(len(row) != raters for row in ratings):
        raise ValueError("every item needs the same number of raters, at least 2")
    items = len(ratings)
    counts = [[row.count(category) for category in categories] for row in ratings]
    agreement = [
        (sum(count * count for count in row) - raters) / (raters * (raters - 1)) for row in counts
    ]
    observed = sum(agreement) / items
    shares = [sum(row[j] for row in counts) / (items * raters) for j in range(len(categories))]
    chance = sum(share * share for share in shares)
    if math.isclose(chance, 1.0):
        return None
    return (observed - chance) / (1 - chance)


def rank_by_text(seed: Video, candidates: Sequence[Video], limit: int) -> list[Video]:
    """Variant b: TF-IDF cosine to the seed only, same exclusions, ties by video ID."""
    kept, _ = filter_candidates(seed.id, candidates)
    seed_doc = document_tokens(seed)
    docs = {video.id: document_tokens(video) for video in kept}
    idf = build_idf([seed_doc, *docs.values()])
    seed_vector = vectorize(seed_doc, idf)
    scored = [(cosine(seed_vector, vectorize(docs[video.id], idf)), video) for video in kept]
    scored.sort(key=lambda item: (-round(item[0], 9), item[1].id))
    return [video for _, video in scored[: max(0, limit)]]


def rank_by_search_order(
    seed: Video, search_order: Sequence[VideoId], candidates: Sequence[Video], limit: int
) -> list[Video]:
    """Variant a: keep YouTube's order, but drop the seed and what the other variants drop."""
    kept, _ = filter_candidates(seed.id, candidates)
    by_id = {video.id: video for video in kept}
    ordered: list[Video] = []
    for video_id in dict.fromkeys(search_order):
        if video_id in by_id:
            ordered.append(by_id[video_id])
    return ordered[: max(0, limit)]
