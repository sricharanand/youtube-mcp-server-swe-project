"""Personalised recommendations from liked videos, playlists and subscriptions (FR-3.2 to FR-3.6).

Pure functions. The user's activity is passed in and never stored (DATA-3).

The profile is a weighted centroid of TF-IDF vectors: liked videos count 1.0, playlist
videos 0.8, subscribed channels 0.5. Only the 20 strongest terms are kept.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from math import sqrt

from ytintel.domain.models import Channel, Untrusted, Video, VideoId
from ytintel.domain.text import description_tokens, tag_tokens, tokenize
from ytintel.domain.tfidf import Vector, build_idf, cosine, vectorize
from ytintel.domain.video_scoring import SearchQuery, document_tokens, is_excluded

MIN_ITEMS = 10  # FR-3.6 (TBD-3)
MAX_SEARCHES = 3  # FR-3.3
TERMS_PER_QUERY = 3
PROFILE_TERMS = 20
MATCHED_TERMS = 2  # terms named in a reason (FR-3.4)

LIKED = "liked videos"
PLAYLISTS = "playlists"
SUBSCRIPTIONS = "subscriptions"
_SOURCE_ORDER = (LIKED, PLAYLISTS, SUBSCRIPTIONS)  # also the tie-break order
_WEIGHTS = {LIKED: 1.0, PLAYLISTS: 0.8, SUBSCRIPTIONS: 0.5}


@dataclass(frozen=True, slots=True)
class InsufficientData:
    """Fewer than MIN_ITEMS items: say how many were found and ask for a topic (FR-3.6)."""

    count: int


@dataclass(frozen=True, slots=True)
class RankedRecommendation:
    video: Video
    score: float  # cosine to the profile, 0.0 to 1.0
    # Profile terms this video shares with the profile. They come from YouTube text, so they
    # are Untrusted (SEC-5); the server builds the one-sentence reason from them (FR-3.4).
    matched_terms: tuple[Untrusted, ...]
    source: str  # "liked videos", "playlists" or "subscriptions": where the first term came from


@dataclass(frozen=True, slots=True)
class Recommendations:
    ranked: tuple[RankedRecommendation, ...]
    excluded_count: int  # liked, in a playlist, missing, private, age-restricted or live
    activity_count: int = 0  # liked + playlist + subscription items read; set by the service


@dataclass(frozen=True, slots=True)
class Doc:
    """The tokens of one item the user has, with the weight of its source."""

    tokens: tuple[str, ...]
    source: str


def _channel_tokens(channel: Channel) -> list[str]:
    return (
        tokenize(channel.title.text) * 2
        + tag_tokens(k.text for k in channel.keywords) * 3
        + description_tokens(channel.description.text)
    )


def user_docs(
    liked: Sequence[Video], playlist_videos: Sequence[Video], channels: Sequence[Channel]
) -> list[Doc]:
    docs = [Doc(tuple(document_tokens(v)), LIKED) for v in liked]
    docs += [Doc(tuple(document_tokens(v)), PLAYLISTS) for v in playlist_videos]
    docs += [Doc(tuple(_channel_tokens(c)), SUBSCRIPTIONS) for c in channels]
    return [d for d in docs if d.tokens]


def _centroid(docs: Sequence[Doc], idf: dict[str, float]) -> tuple[Vector, dict[str, str]]:
    """Top-20 weighted centroid (L2-normalised) and, per term, its strongest source."""
    total: dict[str, float] = defaultdict(float)
    by_source: dict[str, dict[str, float]] = {s: defaultdict(float) for s in _SOURCE_ORDER}
    for doc in docs:
        weight = _WEIGHTS[doc.source]
        for term, value in vectorize(doc.tokens, idf).items():
            total[term] += weight * value
            by_source[doc.source][term] += weight * value
    top = sorted(total, key=lambda t: (-round(total[t], 9), t))[:PROFILE_TERMS]
    norm = sqrt(sum(total[t] ** 2 for t in top))
    if norm == 0.0:
        return {}, {}
    vector = {t: total[t] / norm for t in top}
    source = {
        t: max(
            _SOURCE_ORDER,
            key=lambda s: (round(by_source[s].get(t, 0.0), 9), -_SOURCE_ORDER.index(s)),
        )
        for t in top
    }
    return vector, source


def profile_terms(docs: Sequence[Doc]) -> list[str]:
    """The profile's terms, strongest first (FR-3.2)."""
    vector, _ = _centroid(docs, build_idf([d.tokens for d in docs]))
    return sorted(vector, key=lambda t: (-round(vector[t], 9), t))


def candidate_queries(terms: Sequence[str]) -> list[SearchQuery]:
    """Up to 3 queries from terms[0:3], [3:6], [6:9]; fewer for a small profile (FR-3.3)."""
    queries: list[SearchQuery] = []
    for start in range(0, MAX_SEARCHES * TERMS_PER_QUERY, TERMS_PER_QUERY):
        group = terms[start : start + TERMS_PER_QUERY]
        text = " ".join(t.replace("_", " ") for t in group).strip()
        if text and all(q.text != text for q in queries):
            queries.append(SearchQuery(text))
    return queries


def rank_recommendations(
    docs: Sequence[Doc],
    candidates: Sequence[Video],
    skip_ids: set[VideoId],
    limit: int = 10,
) -> Recommendations:
    """Rank candidates by cosine to the profile. `skip_ids` are the user's liked and playlist
    videos (FR-3.5); candidates with no term in common with the profile are not recommended."""
    seen: set[VideoId] = set()
    kept: list[Video] = []
    excluded = 0
    for video in candidates:
        if video.id in seen:
            continue
        seen.add(video.id)
        if video.id in skip_ids or is_excluded(video):
            excluded += 1
        else:
            kept.append(video)

    candidate_docs = [tuple(document_tokens(v)) for v in kept]
    idf = build_idf([*(d.tokens for d in docs), *candidate_docs])
    profile, source = _centroid(docs, idf)

    scored: list[RankedRecommendation] = []
    for video, tokens in zip(kept, candidate_docs, strict=True):
        vector = vectorize(tokens, idf)
        score = cosine(profile, vector)
        if score <= 0.0:
            continue
        overlap = sorted(
            (t for t in vector if t in profile),
            key=lambda t: (-round(profile[t] * vector[t], 9), t),
        )[:MATCHED_TERMS]
        scored.append(
            RankedRecommendation(
                video,
                score,
                tuple(Untrusted(t.replace("_", " ")) for t in overlap),
                source[overlap[0]],
            )
        )
    scored.sort(key=lambda r: (-round(r.score, 9), r.video.id))
    return Recommendations(tuple(scored[:limit]), excluded)
