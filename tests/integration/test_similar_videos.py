"""find_similar_videos service (FR-1.1 to FR-1.7, AUTH-7, SEC-2, IF-SW-1.2)."""

from typing import Any

import pytest

from ytintel.adapters.storage import Database, SqliteQuotaLedger
from ytintel.adapters.youtube.fixture_provider import FixtureYouTubeProvider
from ytintel.domain.errors import ErrorCode, YtIntelError
from ytintel.domain.models import LedgerEntry, QuotaBucket, VideoId
from ytintel.services import similar_videos

SEED = "fx000000001"
CHANNEL = "UCfixture000000000000001"


def vid(n: int) -> str:
    return f"fx{n:09d}"  # 11 characters


def video(n: int, title: str = "linear algebra lecture", **extra: Any) -> dict[str, Any]:
    return {
        "id": vid(n),
        "title": f"{title} {n}",
        "description": "a lesson on matrices and vectors",
        "tags": ["linear algebra", "matrices", "lesson"],
        "channel_id": CHANNEL,
        "channel_title": "Sample Channel",
        "category_id": "27",
        "duration_seconds": 600,
        **extra,
    }


def data(candidates: int = 14, **extra: Any) -> dict[str, Any]:
    videos = [video(n) for n in range(1, candidates + 2)]  # vid(1) is the seed
    return {"videos": videos, "default_search": [v["id"] for v in videos], **extra}


def run(provider: FixtureYouTubeProvider, db: Database, clock, *, seed: str = SEED, **kw: Any):
    return similar_videos.run(
        VideoId(seed), provider=provider, ledger=SqliteQuotaLedger(db), clock=clock, **kw
    )


def ids(result) -> list[str]:
    return [item.video.id for item in result.ranked]


@pytest.mark.req("FR-1.2", "FR-1.4", "IF-SW-1.2")
def test_happy_path_returns_ten_by_default_with_at_most_3_searches_and_no_write(
    db: Database, clock
) -> None:
    provider = FixtureYouTubeProvider(data())
    result = run(provider, db, clock)
    assert len(result.ranked) == 10
    assert 1 <= provider.count("search_videos") <= 3
    assert provider.count("get_videos") == 2  # the seed, then one batch of candidates
    assert provider.write_count == 0
    scores = [item.score for item in result.ranked]
    assert scores == sorted(scores, reverse=True)
    for item in result.ranked:
        assert 0.0 <= item.score <= 1.0


@pytest.mark.req("FR-1.5")
def test_seed_private_age_restricted_and_deleted_videos_are_left_out(db: Database, clock) -> None:
    videos = [video(n) for n in range(1, 9)]
    videos[2] |= {"is_public": False}  # vid(3)
    videos[3] |= {"age_restricted": True}  # vid(4)
    search = [v["id"] for v in videos] + [vid(98), vid(99)]  # the last two no longer exist
    provider = FixtureYouTubeProvider({"videos": videos, "default_search": search})
    result = run(provider, db, clock)
    assert SEED not in ids(result)
    assert vid(3) not in ids(result) and vid(4) not in ids(result)
    assert ids(result) and len(result.ranked) == 5  # vid(2) and vid(5) to vid(8)
    assert result.excluded_count == 4  # private, age-restricted and the two deleted


@pytest.mark.req("FR-1.4")
def test_fewer_candidates_than_the_limit_is_not_an_error(db: Database, clock) -> None:
    provider = FixtureYouTubeProvider(data(candidates=6))
    assert len(run(provider, db, clock, limit=10).ranked) == 6


@pytest.mark.req("FR-1.4")
def test_limit_cuts_the_list(db: Database, clock) -> None:
    provider = FixtureYouTubeProvider(data())
    assert len(run(provider, db, clock, limit=3).ranked) == 3


@pytest.mark.req("FR-1.3")
def test_same_input_gives_the_same_order(db: Database, clock) -> None:
    first = run(FixtureYouTubeProvider(data()), db, clock)
    second = run(FixtureYouTubeProvider(data()), db, clock)
    assert ids(first) == ids(second)


@pytest.mark.req("FR-1.7")
def test_a_seed_without_tags_still_works(db: Database, clock) -> None:
    payload = data()
    payload["videos"][0]["tags"] = []
    provider = FixtureYouTubeProvider(payload)
    result = run(provider, db, clock)
    assert result.ranked
    assert provider.count("search_videos") >= 1


@pytest.mark.req("FR-1.7")
def test_a_seed_with_no_words_makes_no_search_and_returns_nothing(db: Database, clock) -> None:
    seed = video(1, title="") | {"title": "", "description": "", "tags": []}
    provider = FixtureYouTubeProvider({"videos": [seed], "default_search": [vid(2)]})
    result = run(provider, db, clock)
    assert result.ranked == ()
    assert provider.count("search_videos") == 0  # an empty query would waste a search


@pytest.mark.req("FR-1.6")
def test_unknown_seed_is_unavailable_and_searches_nothing(db: Database, clock) -> None:
    provider = FixtureYouTubeProvider(data())
    with pytest.raises(YtIntelError) as caught:
        run(provider, db, clock, seed=vid(77))
    assert caught.value.code is ErrorCode.RESOURCE_UNAVAILABLE
    assert provider.count("search_videos") == 0


@pytest.mark.req("FR-1.6")
def test_private_seed_is_unavailable(db: Database, clock) -> None:
    payload = data()
    payload["videos"][0]["is_public"] = False
    provider = FixtureYouTubeProvider(payload)
    with pytest.raises(YtIntelError) as caught:
        run(provider, db, clock)
    assert caught.value.code is ErrorCode.RESOURCE_UNAVAILABLE
    assert provider.count("search_videos") == 0


@pytest.mark.req("FR-1.1", "FR-1.4", "SEC-2")
@pytest.mark.parametrize(
    ("seed", "limit"),
    [("abc", 10), ("https://youtu.be/dQw4w9WgXcQ", 10), (SEED, 0), (SEED, 51)],
)
def test_bad_input_is_rejected_with_no_api_call_and_no_quota_used(
    db: Database, clock, seed: str, limit: int
) -> None:
    ledger = SqliteQuotaLedger(db)
    provider = FixtureYouTubeProvider(data())
    with pytest.raises(YtIntelError) as caught:
        similar_videos.run(
            VideoId(seed), limit=limit, provider=provider, ledger=ledger, clock=clock
        )
    assert caught.value.code is ErrorCode.INVALID_INPUT
    assert provider.calls == []
    usage = ledger.usage(clock.now())
    assert (usage.searches_used, usage.units_used) == (0, 0)


@pytest.mark.req("AUTH-7")
def test_not_enough_searches_refuses_before_any_call(db: Database, clock) -> None:
    ledger = SqliteQuotaLedger(db)
    ledger.record(LedgerEntry(clock.now(), "t", "search.list", QuotaBucket.SEARCH, 98, "ok"))
    provider = FixtureYouTubeProvider(data())
    with pytest.raises(YtIntelError) as caught:
        run(provider, db, clock)
    assert caught.value.code is ErrorCode.QUOTA_INSUFFICIENT
    assert provider.calls == []


@pytest.mark.req("AUTH-7", "PERF-2")
def test_a_run_is_charged_for_what_it_used_and_stays_within_the_estimate(
    db: Database, clock
) -> None:
    ledger = SqliteQuotaLedger(db)
    provider = FixtureYouTubeProvider(data(), ledger=ledger, clock=clock)
    similar_videos.run(VideoId(SEED), provider=provider, ledger=ledger, clock=clock)
    usage = ledger.usage(clock.now())
    assert usage.searches_used == provider.count("search_videos") <= 3
    assert usage.units_used == 2  # seed + one batch, 1 unit each
