from datetime import UTC, datetime

import pytest

from ytintel.domain.models import (
    CategoryId,
    ChannelId,
    LiveStatus,
    Untrusted,
    Video,
    VideoId,
)
from ytintel.domain.video_scoring import (
    WEIGHTS,
    build_queries,
    duration_closeness,
    filter_candidates,
    rank_similar,
)

SEED_CHANNEL = ChannelId("UC" + "a" * 22)
OTHER_CHANNEL = ChannelId("UC" + "b" * 22)


def vid(n: int) -> VideoId:
    return VideoId(f"vid{n:08d}")  # synthetic 11-character ID


def make_video(
    n: int,
    *,
    title: str = "linear algebra lecture",
    description: str = "",
    tags: tuple[str, ...] = (),
    channel: ChannelId = SEED_CHANNEL,
    category: str = "27",
    seconds: int = 600,
    public: bool = True,
    age_restricted: bool = False,
    live: LiveStatus = "none",
) -> Video:
    return Video(
        id=vid(n),
        title=Untrusted(title),
        description=Untrusted(description),
        tags=tuple(Untrusted(tag) for tag in tags),
        channel_id=channel,
        channel_title=Untrusted("fixture channel"),
        category_id=CategoryId(category),
        duration_seconds=seconds,
        published_at=datetime(2026, 1, 1, tzinfo=UTC),
        language="en",
        is_public=public,
        age_restricted=age_restricted,
        live_status=live,
    )


SEED = make_video(
    0,
    title="linear algebra matrix tutorial",
    description="matrices vectors and eigenvalues explained",
    tags=("linear algebra", "matrix"),
)


@pytest.mark.req("FR-1.3")
def test_weights_sum_to_one_and_are_equal():
    assert sum(WEIGHTS) == pytest.approx(1.0)
    assert set(WEIGHTS) == {0.25}


@pytest.mark.req("FR-1.2")
def test_fr_1_2_ac1_at_most_three_queries_with_channel_query():
    queries = build_queries(SEED)
    assert 1 <= len(queries) <= 3
    assert all(q.text for q in queries)
    assert queries[-1].channel_id == SEED_CHANNEL
    assert queries[0].channel_id is None


@pytest.mark.req("FR-1.2", "FR-1.7")
def test_fr_1_2_ac2_seed_without_tags_still_gets_queries():
    seed = make_video(0, title="python loops explained", description="for and while loops")
    queries = build_queries(seed)
    assert 1 <= len(queries) <= 3
    assert all(q.text for q in queries)


@pytest.mark.req("FR-1.2")
def test_empty_text_seed_gives_no_empty_query():
    seed = make_video(0, title="", description="", tags=())
    assert build_queries(seed) == []


@pytest.mark.req("FR-1.5")
def test_fr_1_5_ac2_unusable_candidates_are_excluded_and_counted():
    pool = [make_video(n) for n in range(1, 18)]
    pool += [
        make_video(18, public=False),
        make_video(19, age_restricted=True),
        make_video(20, live="live"),
    ]
    result = rank_similar(SEED, pool, limit=50)
    assert len(result.ranked) == 17
    assert result.excluded_count == 3
    shown = {r.video.id for r in result.ranked}
    assert not shown & {vid(18), vid(19), vid(20)}


@pytest.mark.req("FR-1.5")
def test_upcoming_and_zero_length_videos_are_excluded():
    pool = [make_video(1, live="upcoming"), make_video(2, seconds=0), make_video(3)]
    kept, excluded = filter_candidates(SEED.id, pool)
    assert [v.id for v in kept] == [vid(3)]
    assert excluded == 2


@pytest.mark.req("FR-1.5")
def test_fr_1_5_ac1_seed_never_appears_and_is_not_counted():
    pool = [SEED, make_video(1), make_video(1)]  # seed plus a duplicate candidate
    result = rank_similar(SEED, pool)
    assert [r.video.id for r in result.ranked] == [vid(1)]
    assert result.excluded_count == 0


@pytest.mark.req("FR-1.3")
def test_related_candidate_outranks_unrelated_one():
    related = make_video(1, title="linear algebra matrix lecture", tags=("linear algebra",))
    unrelated = make_video(
        2, title="pasta cooking recipe", channel=OTHER_CHANNEL, category="26", seconds=45
    )
    result = rank_similar(SEED, [unrelated, related])
    assert [r.video.id for r in result.ranked] == [vid(1), vid(2)]
    for item in result.ranked:
        assert 0.0 <= item.score <= 1.0
        for value in (
            item.features.text,
            item.features.category,
            item.features.duration,
            item.features.channel_overlap,
        ):
            assert 0.0 <= value <= 1.0


@pytest.mark.req("FR-1.3")
def test_fr_1_3_ac2_same_input_same_order_and_ties_by_id():
    pool = [make_video(3), make_video(2), make_video(5), make_video(4)]  # identical content
    first = rank_similar(SEED, pool)
    second = rank_similar(SEED, list(reversed(pool)))
    assert [r.video.id for r in first.ranked] == [vid(2), vid(3), vid(4), vid(5)]
    assert first == second


@pytest.mark.req("FR-1.4")
def test_fr_1_4_limit_and_short_pools():
    pool = [make_video(n) for n in range(1, 7)]
    assert len(rank_similar(SEED, pool, limit=10).ranked) == 6  # AC-3: fewer, no error
    assert len(rank_similar(SEED, pool, limit=3).ranked) == 3
    assert rank_similar(SEED, pool, limit=0).ranked == ()


@pytest.mark.req("FR-1.7")
def test_fr_1_7_ac2_candidate_without_tags_is_still_scored():
    tagged = make_video(1, title="linear algebra matrix", tags=("matrix",))
    untagged = make_video(2, title="linear algebra matrix", tags=())
    result = rank_similar(SEED, [tagged, untagged])
    assert {r.video.id for r in result.ranked} == {vid(1), vid(2)}
    assert all(r.features.text > 0 for r in result.ranked)


@pytest.mark.req("FR-1.7")
def test_fr_1_7_ac1_seed_without_tags_gives_a_ranking():
    seed = make_video(0, title="linear algebra matrix tutorial", tags=())
    result = rank_similar(seed, [make_video(1, title="linear algebra matrix lecture")])
    assert len(result.ranked) == 1
    assert result.ranked[0].features.text > 0


@pytest.mark.req("FR-1.3")
def test_duration_category_and_channel_features():
    assert duration_closeness(600, 300) == pytest.approx(0.5)
    assert duration_closeness(600, 600) == 1.0
    assert duration_closeness(0, 600) == 0.0

    same = make_video(1, category="27", seconds=300)
    other = make_video(2, category="10", channel=OTHER_CHANNEL, tags=("linear algebra",))
    by_id = {r.video.id: r for r in rank_similar(SEED, [same, other]).ranked}
    assert by_id[vid(1)].features.category == 1.0
    assert by_id[vid(2)].features.category == 0.0
    assert by_id[vid(1)].features.duration == pytest.approx(0.5)
    assert by_id[vid(1)].features.channel_overlap == 1.0  # same channel as the seed
    # seed channel tokens: linear, algebra, linear_algebra, matrix; candidate: first three
    assert by_id[vid(2)].features.channel_overlap == pytest.approx(3 / 4)


@pytest.mark.req("FR-1.3")
def test_score_is_the_equal_weighted_sum_of_the_four_features():
    result = rank_similar(SEED, [make_video(1, seconds=300)])
    item = result.ranked[0]
    f = item.features
    expected = 0.25 * (f.text + f.category + f.duration + f.channel_overlap)
    assert item.score == pytest.approx(expected)
