"""Channel similarity (FR-2.2 to FR-2.5): search queries, three features, ranking.

Pure functions, no I/O. The service decides which calls to make; this module decides what
to search for and how to score what came back.

A channel is described by three things (FR-2.3): the words of its description, keywords and
the tags of its sample videos; the mix of video categories those videos fall in; and how
many subscribers it has, as a band, because the API rounds the count (Sep 2019).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from math import floor, log10

from ytintel.domain.models import (
    Channel,
    ChannelFeatureScores,
    ChannelId,
    RankedChannel,
    Video,
)
from ytintel.domain.text import description_tokens, keywords, tag_tokens, tokenize
from ytintel.domain.tfidf import Vector, build_idf, cosine, vectorize
from ytintel.domain.video_scoring import SearchQuery

MAX_SEARCHES = 3  # FR-2.2: one for the seed's own videos, up to two for candidates
MAX_CANDIDATE_QUERIES = MAX_SEARCHES - 1

# FR-2.3: one third each. The sum is checked once, at import time.
WEIGHTS = (1 / 3, 1 / 3, 1 / 3)
if abs(sum(WEIGHTS) - 1.0) > 1e-9:
    raise ValueError("feature weights must sum to 1")

# The same idea as video_scoring (ADR-0002): keywords and tags count more than the
# description. Whole repeat counts keep the ratios without fractional weights.
_KEYWORD_REPEAT = 3
_TAG_REPEAT = 3
_DESCRIPTION_REPEAT = 2

BAND_SPAN = 3  # bands further apart than this score 0 for subscriber closeness
NEUTRAL_BAND = 0.5  # used when either channel hides its subscriber count


@dataclass(frozen=True, slots=True)
class SimilarChannels:
    ranked: tuple[RankedChannel, ...]
    excluded_count: int  # candidate channels that YouTube no longer returns
    seed: Channel | None = None  # set by the service, so the server can describe the seed


def _texts(items: Sequence[object]) -> list[str]:
    return [
        getattr(item, "text", "").strip() for item in items if getattr(item, "text", "").strip()
    ]


def _keyword_texts(channel: Channel) -> list[str]:
    return _texts(channel.keywords)


def _tag_texts(videos: Sequence[Video]) -> list[str]:
    return _texts([tag for video in videos for tag in video.tags])


def _document(channel: Channel, videos: Sequence[Video]) -> list[str]:
    """Tokens of a channel's keywords, sample-video tags and description."""
    return (
        tag_tokens(_keyword_texts(channel)) * _KEYWORD_REPEAT
        + tag_tokens(_tag_texts(videos)) * _TAG_REPEAT
        + description_tokens(channel.description.text) * _DESCRIPTION_REPEAT
    )


# ----------------------------------------------------------------------------- queries


def seed_video_query(seed: Channel) -> SearchQuery | None:
    """The one search that finds the seed's own videos, so their tags can be read (FR-2.2).

    Restricted to the seed channel. Words come from its keywords, else its title, else its
    description. None when the channel has no usable words: an empty query would waste a
    search and return unrelated videos (spike S4).
    """
    text = (
        " ".join(_keyword_texts(seed)[:3])
        or " ".join(tokenize(seed.title.text)[:5])
        or " ".join(description_tokens(seed.description.text)[:5])
    )
    return SearchQuery(text, seed.id) if text else None


def candidate_queries(seed: Channel, seed_videos: Sequence[Video]) -> list[SearchQuery]:
    """Up to two searches for videos by other channels (FR-2.2).

    1. the top 5 words of the seed's keywords, sample-video tags and description
    2. the 3 most common sample-video tags; with none, the top 5 description words
       (a seed with no keywords still gets a pool, FR-2.2 AC-2)
    """
    keyword_tokens = tokenize(" ".join(_keyword_texts(seed)))
    tag_words = tokenize(" ".join(_tag_texts(seed_videos)))
    description = description_tokens(seed.description.text)
    idf = build_idf([keyword_tokens, tag_words, description])
    first = " ".join(
        keywords(
            keyword_tokens * _KEYWORD_REPEAT + tag_words * _TAG_REPEAT + description,
            idf,
            5,
        )
    )

    counts = Counter(_tag_texts(seed_videos))
    common = sorted(counts, key=lambda tag: (-counts[tag], tag))[:3]
    second = " ".join(common) or " ".join(keywords(description, idf, 5))

    queries: list[SearchQuery] = []
    for text in (first, second):
        query = SearchQuery(text)
        if text and query not in queries:
            queries.append(query)
    return queries[:MAX_CANDIDATE_QUERIES]


# ---------------------------------------------------------------------------- features


def category_vector(videos: Sequence[Video]) -> Vector:
    """L2-normalised counts of video categories; {} when there are no videos."""
    counts = Counter(video.category_id for video in videos)
    norm = sum(c * c for c in counts.values()) ** 0.5
    return {category: count / norm for category, count in counts.items()} if norm else {}


def subscriber_band(count: int) -> int:
    return floor(log10(max(count, 1)))


def subscriber_closeness(seed: int | None, candidate: int | None) -> float:
    """1.0 in the same band, falling by a third per band apart, 0 beyond 3 bands.

    A hidden count (None) on either side is neutral, not zero: we know nothing.
    """
    if seed is None or candidate is None:
        return NEUTRAL_BAND
    gap = abs(subscriber_band(seed) - subscriber_band(candidate))
    return max(0.0, 1.0 - gap / BAND_SPAN)


# ----------------------------------------------------------------------------- ranking


def rank_channels(
    seed: Channel,
    seed_videos: Sequence[Video],
    candidates: Sequence[tuple[Channel, Sequence[Video]]],
    limit: int = 10,
) -> SimilarChannels:
    """Rank candidate channels by the weighted score of FR-2.3 and return the top `limit`.

    `candidates` pairs each channel with its sample videos from the pool. The seed channel
    and repeated channels are dropped (FR-2.5). The order is deterministic: score rounded
    to 9 places, then channel ID (FR-2.3 AC-2).
    """
    seen: set[ChannelId] = {seed.id}
    kept: list[tuple[Channel, Sequence[Video]]] = []
    for channel, videos in candidates:
        if channel.id in seen:
            continue
        seen.add(channel.id)
        kept.append((channel, videos))

    seed_doc = _document(seed, seed_videos)
    docs = {channel.id: _document(channel, videos) for channel, videos in kept}
    idf = build_idf([seed_doc, *docs.values()])
    seed_text = vectorize(seed_doc, idf)
    seed_categories = category_vector(seed_videos)

    w_text, w_category, w_band = WEIGHTS
    ranked: list[RankedChannel] = []
    for channel, videos in kept:
        features = ChannelFeatureScores(
            text=cosine(seed_text, vectorize(docs[channel.id], idf)),
            category_mix=cosine(seed_categories, category_vector(videos)),
            subscriber_band=subscriber_closeness(seed.subscriber_count, channel.subscriber_count),
        )
        score = min(
            1.0,
            w_text * features.text
            + w_category * features.category_mix
            + w_band * features.subscriber_band,
        )
        ranked.append(RankedChannel(channel, score, features))

    ranked.sort(key=lambda item: (-round(item.score, 9), item.channel.id))
    return SimilarChannels(tuple(ranked[:limit]), excluded_count=0)
