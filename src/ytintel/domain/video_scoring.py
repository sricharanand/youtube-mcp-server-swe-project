"""Similar-video scoring: search queries, exclusions, four features, ranking.

Covers FR-1.2 to FR-1.7. Pure functions, no I/O. The service (#49) runs the searches and
`videos.list` calls through the provider and hands the fetched `Video` objects to
`rank_similar`.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from ytintel.domain.models import (
    ChannelId,
    RankedVideo,
    Video,
    VideoFeatureScores,
    VideoId,
)
from ytintel.domain.text import description_tokens, keywords, tag_tokens, tokenize
from ytintel.domain.tfidf import build_idf, cosine, vectorize

MAX_QUERIES = 3  # FR-1.2: at most 3 search.list calls per request

# text, category, duration, channel overlap: equal weights (TBD-1, closed)
WEIGHTS = (0.25, 0.25, 0.25, 0.25)
if abs(sum(WEIGHTS) - 1.0) > 1e-9:
    raise ValueError("feature weights must sum to 1")

# ADR-0002 weights fields title x2, tags x1.5, description x1. Doubling them gives whole
# repeat counts (4, 3, 2) with the same ratios, so the cosine is unchanged.
_TITLE_REPEAT = 4
_TAG_REPEAT = 3
_DESCRIPTION_REPEAT = 2


@dataclass(frozen=True, slots=True)
class SearchQuery:
    text: str
    channel_id: ChannelId | None = None  # set: restrict the search to this channel


@dataclass(frozen=True, slots=True)
class SimilarVideos:
    ranked: tuple[RankedVideo, ...]
    excluded_count: int  # private, age-restricted, live/upcoming or zero-length candidates
    seed: Video | None = None  # set by the service, so the server can describe the seed (SK-2.1)


def _tag_texts(video: Video) -> list[str]:
    return [tag.text for tag in video.tags]


def build_queries(seed: Video) -> list[SearchQuery]:
    """Up to 3 search queries derived from the seed (FR-1.2).

    1. top 5 title keywords
    2. the first 3 tags; with no tags, top 5 description keywords (FR-1.7)
    3. top 3 keywords overall, restricted to the seed's channel
    """
    title = tokenize(seed.title.text)
    tags = tag_tokens(_tag_texts(seed))
    description = description_tokens(seed.description.text)
    idf = build_idf([title, tags, description])

    if seed.tags:
        second = " ".join(t.strip() for t in _tag_texts(seed)[:3] if t.strip())
    else:
        second = " ".join(keywords(description, idf, 5))

    drafts = [
        SearchQuery(" ".join(keywords(title, idf, 5))),
        SearchQuery(second),
        SearchQuery(" ".join(keywords(title + tags + description, idf, 3)), seed.channel_id),
    ]
    queries: list[SearchQuery] = []
    for draft in drafts:
        if draft.text and draft not in queries:
            queries.append(draft)
    return queries[:MAX_QUERIES]


def is_excluded(video: Video) -> bool:
    """FR-1.5: not public, age-restricted, live or upcoming, or no playable length."""
    return (
        not video.is_public
        or video.age_restricted
        or video.live_status != "none"
        or video.duration_seconds <= 0
    )


def filter_candidates(seed_id: VideoId, candidates: Sequence[Video]) -> tuple[list[Video], int]:
    """Drop the seed and duplicates silently, and count the videos excluded by FR-1.5."""
    kept: list[Video] = []
    excluded = 0
    seen: set[VideoId] = {seed_id}
    for video in candidates:
        if video.id in seen:
            continue
        seen.add(video.id)
        if is_excluded(video):
            excluded += 1
        else:
            kept.append(video)
    return kept, excluded


def _document(video: Video) -> list[str]:
    """Tokens of title, tags and description. A video with no tags uses the other two."""
    return (
        tokenize(video.title.text) * _TITLE_REPEAT
        + tag_tokens(_tag_texts(video)) * _TAG_REPEAT
        + description_tokens(video.description.text) * _DESCRIPTION_REPEAT
    )


def document_tokens(video: Video) -> list[str]:
    """The field-weighted tokens of a video (ADR-0002), for services that score against a topic."""
    return _document(video)


def duration_closeness(seed_seconds: int, candidate_seconds: int) -> float:
    if seed_seconds <= 0 or candidate_seconds <= 0:
        return 0.0
    return min(seed_seconds, candidate_seconds) / max(seed_seconds, candidate_seconds)


def _jaccard(a: set[str], b: set[str]) -> float:
    union = a | b
    return len(a & b) / len(union) if union else 0.0


def rank_similar(seed: Video, candidates: Sequence[Video], limit: int = 10) -> SimilarVideos:
    """Rank candidates by the weighted score of FR-1.3 and return the top `limit`.

    Channel overlap (needs an SRS v1.1 definition): 1.0 for the seed's channel, else the
    Jaccard overlap between the candidate's tag tokens and the tag tokens of the seed
    channel's videos in this pool; 0.0 when there are no tags.
    """
    kept, excluded = filter_candidates(seed.id, candidates)

    seed_doc = _document(seed)
    docs = {video.id: _document(video) for video in kept}
    idf = build_idf([seed_doc, *docs.values()])
    seed_vector = vectorize(seed_doc, idf)

    seed_channel_tags = {
        token
        for video in [seed, *(v for v in kept if v.channel_id == seed.channel_id)]
        for token in tag_tokens(_tag_texts(video))
    }

    ranked: list[RankedVideo] = []
    for video in kept:
        if video.channel_id == seed.channel_id:
            overlap = 1.0
        else:
            overlap = _jaccard(seed_channel_tags, set(tag_tokens(_tag_texts(video))))
        features = VideoFeatureScores(
            text=cosine(seed_vector, vectorize(docs[video.id], idf)),
            category=1.0 if video.category_id == seed.category_id else 0.0,
            duration=duration_closeness(seed.duration_seconds, video.duration_seconds),
            channel_overlap=overlap,
        )
        parts = (features.text, features.category, features.duration, features.channel_overlap)
        score = sum(w * f for w, f in zip(WEIGHTS, parts, strict=True))
        ranked.append(RankedVideo(video=video, score=min(1.0, max(0.0, score)), features=features))

    # Same input, same order: score descending, ties by video ID (FR-1.3 AC-2).
    ranked.sort(key=lambda item: (-round(item.score, 9), item.video.id))
    return SimilarVideos(ranked=tuple(ranked[: max(0, limit)]), excluded_count=excluded)
