"""Ranking metrics and the two baseline rankers (standout item #50)."""

import math
from datetime import UTC, datetime

import pytest

from ytintel.domain.models import CategoryId, ChannelId, Untrusted, Video, VideoId
from ytintel.domain.ranking_eval import (
    dcg,
    fleiss_kappa,
    mean_gain,
    ndcg_at_k,
    precision_at_k,
    rank_by_search_order,
    rank_by_text,
    same_channel_share,
)


def vid(name: str) -> VideoId:
    return VideoId(f"{name:_<11}"[:11])


def video(
    name: str,
    title: str = "linear algebra vectors",
    *,
    channel: str = "a",
    public: bool = True,
    seconds: int = 600,
) -> Video:
    return Video(
        id=vid(name),
        title=Untrusted(title),
        description=Untrusted(""),
        tags=(),
        channel_id=ChannelId(f"UCfixture{channel:_<15}"),
        channel_title=Untrusted(channel),
        category_id=CategoryId("27"),
        duration_seconds=seconds,
        published_at=datetime(2026, 1, 1, tzinfo=UTC),
        language="en",
        is_public=public,
        age_restricted=False,
        live_status="none",
    )


GAINS = {vid("a"): 2.0, vid("b"): 1.0, vid("c"): 0.0}


@pytest.mark.req("TQ-1")
def test_dcg_discounts_each_position_by_log2() -> None:
    assert dcg([2, 1, 0], 3) == pytest.approx(2 + 1 / math.log2(3))
    assert dcg([2, 1, 0], 1) == 2
    assert dcg([], 5) == 0


@pytest.mark.req("TQ-1")
def test_the_best_order_scores_one_and_a_worse_order_less() -> None:
    assert ndcg_at_k([vid("a"), vid("b"), vid("c")], GAINS) == pytest.approx(1.0)
    worse = ndcg_at_k([vid("b"), vid("a"), vid("c")], GAINS)
    expected = (1 + 2 / math.log2(3)) / (2 + 1 / math.log2(3))
    assert worse == pytest.approx(expected) and worse < 1


@pytest.mark.req("TQ-1")
def test_ndcg_counts_an_unlabelled_item_as_zero_and_never_returns_nan() -> None:
    assert ndcg_at_k([vid("x"), vid("a")], GAINS) < 1
    assert ndcg_at_k([vid("a")], {vid("a"): 0.0, vid("b"): 0.0}) == 0.0
    assert ndcg_at_k([], GAINS) == 0.0


@pytest.mark.req("TQ-1")
def test_ndcg_only_looks_at_the_first_k_positions() -> None:
    gains = {vid(f"v{i}"): 1.0 for i in range(12)}
    ranked = [vid(f"v{i}") for i in range(12)]
    assert ndcg_at_k(ranked, gains, k=10) == pytest.approx(1.0)


@pytest.mark.req("TQ-1")
def test_precision_counts_items_at_or_above_the_threshold_and_divides_by_k() -> None:
    gains = {vid("a"): 2.0, vid("b"): 1.0, vid("c"): 0.66, vid("d"): 0.0}
    ranked = [vid("a"), vid("b"), vid("c"), vid("d"), vid("e")]
    assert precision_at_k(ranked, gains, k=5) == pytest.approx(2 / 5)
    assert precision_at_k(ranked[:2], gains, k=5) == pytest.approx(2 / 5)  # a short list pays
    assert precision_at_k(ranked, gains, k=2) == 1.0


@pytest.mark.req("TQ-1")
def test_same_channel_share() -> None:
    seed = ChannelId("UC" + "s" * 22)
    other = ChannelId("UC" + "o" * 22)
    assert same_channel_share(seed, [seed, other, seed, other]) == 0.5
    assert same_channel_share(seed, []) == 0.0


@pytest.mark.req("TQ-1")
def test_mean_gain() -> None:
    assert mean_gain([2, 1, 0]) == 1.0


@pytest.mark.req("TQ-1")
def test_kappa_is_one_for_full_agreement_and_matches_a_hand_calculation() -> None:
    assert fleiss_kappa([[0, 0, 0], [1, 1, 1], [2, 2, 2]]) == pytest.approx(1.0)
    # Pbar = (1/3 + 1/3 + 1 + 1) / 4, Pe = 0.5 * 0.5 + 0.5 * 0.5, kappa = (2/3 - 1/2) / (1/2)
    rows = [[0, 0, 1], [0, 1, 1], [1, 1, 1], [0, 0, 0]]
    assert fleiss_kappa(rows) == pytest.approx(1 / 3)


@pytest.mark.req("TQ-1")
def test_kappa_is_undefined_when_everyone_always_gives_the_same_label() -> None:
    assert fleiss_kappa([[1, 1, 1], [1, 1, 1]]) is None


@pytest.mark.req("TQ-1")
def test_kappa_rejects_ragged_or_single_rater_input() -> None:
    with pytest.raises(ValueError, match="same number of raters"):
        fleiss_kappa([[0, 1, 2], [0, 1]])
    with pytest.raises(ValueError, match="at least 2"):
        fleiss_kappa([[0], [1]])
    with pytest.raises(ValueError, match="no ratings"):
        fleiss_kappa([])


@pytest.mark.req("TQ-1")
def test_text_baseline_puts_the_closest_wording_first_and_is_deterministic() -> None:
    seed = video("seed", "linear algebra vectors and matrices")
    near = video("near", "linear algebra vectors matrices explained")
    far = video("far", "cooking pasta tonight")
    first = rank_by_text(seed, [far, near], limit=10)
    assert [v.id for v in first] == [near.id, far.id]
    tie_a, tie_b = video("zzz", "same words"), video("aaa", "same words")
    ranked = rank_by_text(seed, [tie_a, tie_b], limit=10)
    assert [v.id for v in ranked] == [tie_b.id, tie_a.id]  # equal scores go by video ID


@pytest.mark.req("TQ-1")
def test_both_baselines_drop_the_seed_and_unusable_videos_like_the_full_score() -> None:
    seed = video("seed")
    private = video("priv", public=False)
    zero = video("zero", seconds=0)
    good = video("good")
    pool = [seed, private, zero, good]
    assert [v.id for v in rank_by_text(seed, pool, limit=10)] == [good.id]
    order = [seed.id, private.id, zero.id, good.id]
    assert [v.id for v in rank_by_search_order(seed, order, pool, limit=10)] == [good.id]


@pytest.mark.req("TQ-1")
def test_search_order_keeps_the_given_order_ignores_repeats_and_limits() -> None:
    seed = video("seed")
    a, b, c = video("a"), video("b"), video("c")
    ranked = rank_by_search_order(seed, [c.id, a.id, c.id, b.id, vid("gone")], [a, b, c], 2)
    assert [v.id for v in ranked] == [c.id, a.id]
