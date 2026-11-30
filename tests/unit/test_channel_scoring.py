"""Channel similarity: queries, the three features and the ranking (FR-2.2 to FR-2.5)."""

from datetime import UTC, datetime

import pytest

from ytintel.domain.channel_scoring import (
    WEIGHTS,
    candidate_queries,
    category_vector,
    rank_channels,
    seed_video_query,
    subscriber_closeness,
)
from ytintel.domain.models import Channel, ChannelId, PlaylistId, Untrusted, Video, VideoId


def cid(n: int) -> ChannelId:
    return ChannelId(f"UCfixture{n:015d}")


def channel(
    n: int,
    *,
    title: str = "Sample Channel",
    description: str = "",
    keywords: tuple[str, ...] = (),
    subs: int | None = 10_000,
) -> Channel:
    return Channel(
        id=cid(n),
        title=Untrusted(title),
        description=Untrusted(description),
        keywords=tuple(Untrusted(k) for k in keywords),
        subscriber_count=subs,
        video_count=20,
        uploads_playlist_id=PlaylistId(f"UU{n:022d}"),
    )


def video(n: int, owner: int, *, tags: tuple[str, ...] = (), category: str = "27") -> Video:
    return Video(
        id=VideoId(f"fx{n:09d}"),
        title=Untrusted(f"lecture {n}"),
        description=Untrusted(""),
        tags=tuple(Untrusted(t) for t in tags),
        channel_id=cid(owner),
        channel_title=Untrusted("Sample Channel"),
        category_id=category,  # type: ignore[arg-type]
        duration_seconds=600,
        published_at=datetime(2026, 1, 1, tzinfo=UTC),
        language="en",
        is_public=True,
        age_restricted=False,
        live_status="none",
    )


SEED = channel(1, description="linear algebra and matrices", keywords=("linear algebra",))
SEED_VIDEOS = [video(1, 1, tags=("linear algebra", "matrices")), video(2, 1, tags=("vectors",))]


@pytest.mark.req("FR-2.3")
def test_weights_are_equal_thirds_that_sum_to_one() -> None:
    assert WEIGHTS == (1 / 3, 1 / 3, 1 / 3)
    assert abs(sum(WEIGHTS) - 1.0) < 1e-9


@pytest.mark.req("FR-2.3")
@pytest.mark.parametrize(
    ("seed", "other", "expected"),
    [
        (10_000, 10_000, 1.0),  # same band
        (10_000, 99_999, 1.0),  # 99,999 is still band 4
        (10_000, 1_000, 2 / 3),  # one band apart
        (10_000, 100, 1 / 3),  # two bands apart
        (10_000, 10, 0.0),  # three bands apart
        (10_000, 1, 0.0),  # more than three
        (0, 1, 1.0),  # zero counts as 1
        (None, 10_000, 0.5),  # hidden count: neutral
        (10_000, None, 0.5),
        (None, None, 0.5),
    ],
)
def test_subscriber_closeness(seed: int | None, other: int | None, expected: float) -> None:
    assert subscriber_closeness(seed, other) == pytest.approx(expected)


@pytest.mark.req("FR-2.3")
def test_category_vector_is_a_unit_vector_or_empty() -> None:
    assert category_vector([]) == {}
    vector = category_vector([video(1, 1, category="27"), video(2, 1, category="28")])
    assert sum(v * v for v in vector.values()) == pytest.approx(1.0)


@pytest.mark.req("FR-2.3")
def test_related_channel_outranks_an_unrelated_one_and_features_stay_in_range() -> None:
    related = channel(2, description="matrices and vectors", keywords=("linear algebra",))
    unrelated = channel(3, description="pasta recipes", keywords=("cooking",), subs=3)
    candidates = [
        (unrelated, [video(10, 3, tags=("cooking",), category="26")]),
        (related, [video(11, 2, tags=("linear algebra", "vectors"))]),
    ]
    result = rank_channels(SEED, SEED_VIDEOS, candidates)
    assert [r.channel.id for r in result.ranked] == [cid(2), cid(3)]
    for item in result.ranked:
        assert 0.0 <= item.score <= 1.0
        for value in (
            item.features.text,
            item.features.category_mix,
            item.features.subscriber_band,
        ):
            assert 0.0 <= value <= 1.0
    best = result.ranked[0]
    assert best.score == pytest.approx(
        (best.features.text + best.features.category_mix + best.features.subscriber_band) / 3
    )


@pytest.mark.req("FR-2.3")
def test_sample_video_tags_count_towards_the_text_score() -> None:
    bare = channel(2, description="a channel")
    tagged = channel(3, description="a channel")
    result = rank_channels(
        SEED,
        SEED_VIDEOS,
        [(bare, [video(10, 2)]), (tagged, [video(11, 3, tags=("linear algebra", "matrices"))])],
    )
    assert result.ranked[0].channel.id == cid(3)


@pytest.mark.req("FR-2.5")
def test_seed_and_repeated_channels_are_dropped() -> None:
    other = channel(2, description="matrices")
    result = rank_channels(
        SEED, SEED_VIDEOS, [(SEED, SEED_VIDEOS), (other, []), (other, [])], limit=10
    )
    assert [r.channel.id for r in result.ranked] == [cid(2)]


@pytest.mark.req("FR-2.3")
def test_same_input_gives_the_same_order_and_ties_break_by_channel_id() -> None:
    twins = [(channel(n, description="matrices"), [video(n, n)]) for n in (5, 3, 4)]
    first = rank_channels(SEED, SEED_VIDEOS, twins)
    second = rank_channels(SEED, SEED_VIDEOS, list(reversed(twins)))
    assert [r.channel.id for r in first.ranked] == [r.channel.id for r in second.ranked]
    assert [r.channel.id for r in first.ranked] == [cid(3), cid(4), cid(5)]


@pytest.mark.req("FR-2.4")
def test_limit_cuts_the_list_and_fewer_candidates_is_not_an_error() -> None:
    pool = [(channel(n, description="matrices"), [video(n, n)]) for n in range(2, 8)]
    assert len(rank_channels(SEED, SEED_VIDEOS, pool, limit=3).ranked) == 3
    assert len(rank_channels(SEED, SEED_VIDEOS, pool[:4], limit=10).ranked) == 4


@pytest.mark.req("FR-2.3")
def test_a_seed_with_no_text_scores_zero_without_dividing_by_zero() -> None:
    empty_seed = channel(1, title="", description="")
    result = rank_channels(empty_seed, [], [(channel(2, description="matrices"), [video(10, 2)])])
    assert result.ranked[0].features.text == 0.0
    assert result.ranked[0].features.category_mix == 0.0


@pytest.mark.req("FR-2.2")
def test_seed_video_query_is_restricted_to_the_seed_and_never_empty() -> None:
    query = seed_video_query(SEED)
    assert query is not None and query.channel_id == SEED.id and query.text == "linear algebra"
    assert seed_video_query(channel(1, keywords=(), title="Math Hub")) is not None  # title words
    assert seed_video_query(channel(1, title="", description="")) is None  # nothing to search


@pytest.mark.req("FR-2.2")
def test_candidate_queries_use_keywords_and_tags_and_stay_within_two_searches() -> None:
    queries = candidate_queries(SEED, SEED_VIDEOS)
    assert 1 <= len(queries) <= 2
    assert all(q.text.strip() and q.channel_id is None for q in queries)
    assert "_" not in " ".join(q.text for q in queries)  # no joined tag tokens in a query


@pytest.mark.req("FR-2.2")
def test_a_seed_with_no_keywords_still_gets_queries_from_video_tags() -> None:
    seed = channel(1, description="", keywords=())
    queries = candidate_queries(seed, SEED_VIDEOS)
    assert queries
    assert any("linear algebra" in q.text or "vectors" in q.text for q in queries)


@pytest.mark.req("FR-2.2")
def test_a_seed_with_no_words_at_all_gets_no_queries() -> None:
    assert candidate_queries(channel(1, title="", description=""), []) == []
