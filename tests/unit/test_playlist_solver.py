import itertools
import random
from datetime import UTC, datetime

import pytest

from ytintel.domain.models import (
    CategoryId,
    ChannelId,
    PlaylistConstraints,
    Untrusted,
    Video,
    VideoId,
)
from ytintel.domain.playlist_solver import Candidate, language_matches, solve

CHANNEL = ChannelId("UC" + "a" * 22)


def vid(n: int) -> VideoId:
    return VideoId(f"vid{n:08d}")  # synthetic 11-character ID


def make_video(
    n: int,
    minutes: float = 10,
    *,
    language: str | None = "en",
    public: bool = True,
    age_restricted: bool = False,
    seconds: int | None = None,
) -> Video:
    return Video(
        id=vid(n),
        title=Untrusted(f"fixture video {n}"),
        description=Untrusted(""),
        tags=(),
        channel_id=CHANNEL,
        channel_title=Untrusted("fixture channel"),
        category_id=CategoryId("27"),
        duration_seconds=round(minutes * 60) if seconds is None else seconds,
        published_at=datetime(2026, 1, 1, tzinfo=UTC),
        language=language,
        is_public=public,
        age_restricted=age_restricted,
        live_status="none",
    )


def cand(n: int, minutes: float = 10, relevance: float = 0.5, **kwargs) -> Candidate:
    return Candidate(make_video(n, minutes, **kwargs), relevance)


def constraints(total: int, max_video: int = 120, language: str = "en") -> PlaylistConstraints:
    return PlaylistConstraints(
        topic="linear algebra",
        total_minutes=total,
        max_video_minutes=max_video,
        language=language,
    )


def ids(proposal) -> list[VideoId]:
    return [v.id for v in proposal.videos]


@pytest.mark.req("FR-5.2")
def test_adr_0003_greedy_trap_dp_finds_60_plus_58():
    # Window for 120 min is 114..126. Greedy takes the 70 and is stuck at 70.
    pool = [cand(1, 70, 0.9), cand(2, 60, 0.5), cand(3, 58, 0.4)]
    result = solve(pool, constraints(120))
    assert set(ids(result)) == {vid(2), vid(3)}
    assert result.total_seconds == 118 * 60
    assert result.within_tolerance
    assert result.shortfall_seconds == 0


@pytest.mark.req("FR-5.2")
def test_fr_5_2_ac1_total_inside_five_percent_window():
    pool = [cand(n, 5 + (n % 7) * 3, 0.1 + (n % 9) / 10) for n in range(1, 41)]
    result = solve(pool, constraints(120))
    assert 114 * 60 <= result.total_seconds <= 126 * 60
    assert result.within_tolerance


@pytest.mark.req("FR-5.2")
def test_fr_5_2_ac2_ten_minute_target_stays_between_9_5_and_10_5():
    pool = [cand(n, 2 + n % 5, 0.5) for n in range(1, 20)]
    result = solve(pool, constraints(10))
    assert 570 <= result.total_seconds <= 630


@pytest.mark.req("FR-5.2")
def test_fr_5_2_ac3_same_input_any_order_same_proposal():
    pool = [cand(n, 4 + n % 6, round(0.1 + (n % 8) / 10, 1)) for n in range(1, 31)]
    first = solve(pool, constraints(60))
    shuffled = list(pool)
    random.Random(7).shuffle(shuffled)  # noqa: S311
    assert solve(shuffled, constraints(60)) == first
    assert solve(pool, constraints(60)) == first


@pytest.mark.req("FR-5.9")
def test_fr_5_9_ac1_video_over_the_maximum_length_is_excluded():
    pool = [cand(1, 8), cand(2, 19.9833333333), cand(3, 20), cand(4, 20 + 1 / 60)]
    result = solve(pool, constraints(30, max_video=20))
    assert vid(4) not in ids(result)
    assert result.excluded_count == 1
    assert set(ids(result)) <= {vid(1), vid(2), vid(3)}


@pytest.mark.req("FR-5.9")
def test_fr_5_9_ac2_unknown_language_is_excluded_and_subtags_match():
    pool = [cand(n, 5) for n in range(1, 17)]
    pool += [cand(n, 5, language=None) for n in range(17, 21)]
    result = solve(pool, constraints(40))
    assert result.excluded_count == 4
    assert not set(ids(result)) & {vid(n) for n in range(17, 21)}
    assert language_matches("en-US", "en")
    assert language_matches("EN", "en-GB")
    assert not language_matches("fr", "en")
    assert not language_matches(None, "en")


@pytest.mark.req("FR-1.5")
def test_unusable_videos_are_excluded_on_the_ids_path_too():
    pool = [
        cand(1, 10),
        cand(2, 10, public=False),
        cand(3, 10, age_restricted=True),
        cand(4, 0, seconds=0),
        cand(5, 10),
    ]
    result = solve(pool, constraints(20))
    assert set(ids(result)) == {vid(1), vid(5)}
    assert result.excluded_count == 3


@pytest.mark.req("FR-5.6")
def test_fr_5_6_ac1_closest_proposal_and_shortfall():
    pool = [cand(n, 10) for n in range(1, 8)]  # 70 minutes qualify
    result = solve(pool, constraints(120, max_video=20))
    assert result.total_seconds == 70 * 60
    assert not result.within_tolerance
    assert result.shortfall_seconds == 50 * 60
    assert len(result.videos) == 7


@pytest.mark.req("FR-5.6")
def test_fr_5_6_ac2_nothing_qualifies_gives_no_proposal():
    pool = [cand(1, 30), cand(2, 45)]
    result = solve(pool, constraints(60, max_video=20))
    assert result.videos == ()
    assert result.total_seconds == 0
    assert result.excluded_count == 2
    assert result.shortfall_seconds == 3600
    assert not result.within_tolerance
    assert solve([], constraints(60)).videos == ()


@pytest.mark.req("FR-5.6")
def test_closest_overshoot_when_nothing_fits_the_window():
    result = solve([cand(1, 20)], constraints(10, max_video=30))
    assert ids(result) == [vid(1)]
    assert result.total_seconds == 1200
    assert result.shortfall_seconds == -600  # negative: over the target
    assert not result.within_tolerance


@pytest.mark.req("FR-5.6")
def test_every_video_longer_than_twice_the_target_returns_the_shortest():
    pool = [cand(1, 25, 0.9), cand(2, 22, 0.1), cand(3, 22, 0.8)]
    result = solve(pool, constraints(10, max_video=30))
    assert ids(result) == [vid(3)]  # 22 minutes is shortest; ties go to higher relevance
    assert result.shortfall_seconds == -12 * 60


@pytest.mark.req("FR-5.6")
def test_shortfall_is_signed_positive_when_short_negative_when_over():
    # Only totals above the 114..126 minute window are reachable: 130 and 140 minutes.
    over = solve([cand(1, 130), cand(2, 140)], constraints(120, max_video=150))
    assert over.total_seconds == 130 * 60
    assert not over.within_tolerance
    assert over.shortfall_seconds == -10 * 60
    # Only totals below the window are reachable: 100 minutes.
    short = solve([cand(1, 100)], constraints(120, max_video=150))
    assert short.shortfall_seconds == 20 * 60


@pytest.mark.req("FR-5.6")
def test_tie_between_under_and_over_prefers_under_the_target():
    pool = [cand(1, 6), cand(2, 14)]  # target 10 min: 6 and 14 are both 4 away
    result = solve(pool, constraints(10, max_video=30))
    assert ids(result) == [vid(1)]


@pytest.mark.req("FR-5.4")
def test_playlist_order_is_relevance_descending_then_id():
    pool = [cand(1, 10, 0.2), cand(2, 10, 0.9), cand(4, 10, 0.5), cand(3, 10, 0.5)]
    result = solve(pool, constraints(40))
    assert ids(result) == [vid(2), vid(3), vid(4), vid(1)]
    assert result.total_seconds == sum(v.duration_seconds for v in result.videos)


@pytest.mark.req("FR-5.2")
def test_duplicate_ids_are_ignored_not_counted():
    pool = [cand(1, 10), cand(1, 10), cand(2, 10)]
    result = solve(pool, constraints(20))
    assert ids(result) == [vid(1), vid(2)]
    assert result.excluded_count == 0


@pytest.mark.req("FR-5.1")
def test_total_minutes_must_be_positive():
    with pytest.raises(ValueError):
        solve([cand(1)], constraints(0))


# ---- oracle: compare with exhaustive search on small random pools ----------------------

SCALE = 1_000_000


def brute_force(pool: list[Candidate], total_minutes: int) -> list[VideoId]:
    target = total_minutes * 60
    low = -(-target * 95 // 100)
    high = target * 105 // 100
    subsets = []
    for size in range(1, len(pool) + 1):
        for combo in itertools.combinations(pool, size):
            s = sum(c.video.duration_seconds for c in combo)
            rel = sum(round(c.relevance * SCALE) for c in combo)
            subsets.append((s, rel, len(combo), tuple(sorted(c.video.id for c in combo))))
    window = [x for x in subsets if low <= x[0] <= high]
    if window:
        # maximise (relevance, -distance, -count, -total); smallest ID list on a tie
        pick = min(window, key=lambda x: (-x[1], abs(x[0] - target), x[2], x[0], x[3]))
    else:
        pick = min(subsets, key=lambda x: (abs(x[0] - target), x[0], -x[1], x[2], x[3]))
    return list(pick[3])


@pytest.mark.req("FR-5.2", "FR-5.6")
def test_matches_exhaustive_search_including_ties():
    rng = random.Random(2026)  # noqa: S311
    lengths = [5, 7, 10, 15, 20, 25]
    for _ in range(300):
        n = rng.randint(1, 9)
        order = list(range(1, n + 1))
        rng.shuffle(order)
        pool = [cand(i, rng.choice(lengths), rng.choice([0.2, 0.4, 0.5, 0.7, 0.9])) for i in order]
        total = rng.choice([10, 20, 30, 45, 60])
        result = solve(pool, constraints(total, max_video=60))
        assert sorted(ids(result)) == brute_force(pool, total), (
            total,
            [(c.video.id, c.video.duration_seconds, c.relevance) for c in pool],
        )


@pytest.mark.req("FR-5.2")
def test_relevance_is_never_below_greedys_when_greedy_lands_in_the_window():
    rng = random.Random(11)  # noqa: S311
    for _ in range(200):
        pool = [
            cand(i, rng.choice([5, 8, 10, 12, 15, 20]), rng.choice([0.1, 0.3, 0.6, 0.9]))
            for i in range(1, rng.randint(3, 12) + 1)
        ]
        total = rng.choice([20, 30, 60])
        target = total * 60
        low, high = -(-target * 95 // 100), target * 105 // 100
        greedy_total, greedy_rel = 0, 0.0
        for c in sorted(pool, key=lambda c: (-c.relevance, c.video.id)):
            if greedy_total + c.video.duration_seconds <= high:
                greedy_total += c.video.duration_seconds
                greedy_rel += c.relevance
        result = solve(pool, constraints(total, max_video=60))
        if low <= greedy_total <= high:
            by_id = {c.video.id: c.relevance for c in pool}
            assert sum(by_id[i] for i in ids(result)) >= greedy_rel - 1e-6
