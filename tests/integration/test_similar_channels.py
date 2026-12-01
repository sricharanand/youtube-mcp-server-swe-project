"""find_similar_channels service (FR-2.1 to FR-2.6, AUTH-7, SEC-2, IF-SW-1.3)."""

from typing import Any

import pytest

from ytintel.adapters.storage import Database, SqliteQuotaLedger
from ytintel.adapters.youtube.fixture_provider import FixtureYouTubeProvider
from ytintel.domain import cost_model
from ytintel.domain.errors import ErrorCode, YtIntelError
from ytintel.domain.ids import ChannelRef, parse_channel_ref
from ytintel.domain.models import LedgerEntry, QuotaBucket
from ytintel.services import similar_channels


def cid(n: int) -> str:
    return f"UCfixture{n:015d}"  # 24 characters


def vid(n: int) -> str:
    return f"fx{n:09d}"  # 11 characters


SEED = cid(1)


def make_video(n: int, owner: int, tags: tuple[str, ...] = ("linear algebra", "lesson")) -> dict:
    return {
        "id": vid(n),
        "title": f"linear algebra lecture {n}",
        "description": "matrices and vectors",
        "tags": list(tags),
        "channel_id": cid(owner),
        "channel_title": f"Sample Channel {owner}",
        "category_id": "27",
        "duration_seconds": 600,
    }


def make_channel(n: int, **extra: Any) -> dict:
    return {
        "id": cid(n),
        "title": f"Sample Channel {n}",
        "description": "lessons on matrices and vectors",
        "keywords": ["linear algebra"],
        "subscriber_count": 10_000,
        "video_count": 20,
        **extra,
    }


def data(candidates: int = 12, **extra: Any) -> dict[str, Any]:
    """A seed channel (id 1) with 3 videos, and `candidates` other channels with 3 each."""
    owners = range(1, candidates + 2)
    videos = [make_video(10 * n + k, n) for n in owners for k in range(3)]
    return {
        "videos": videos,
        "channels": [make_channel(n) for n in owners],
        "default_search": [v["id"] for v in videos],
        **extra,
    }


def run(
    provider: FixtureYouTubeProvider,
    db: Database,
    clock,
    ref: ChannelRef | None = None,
    **kw: Any,
):
    return similar_channels.run(
        ref or ChannelRef("id", SEED),
        provider=provider,
        ledger=SqliteQuotaLedger(db),
        clock=clock,
        **kw,
    )


def ids(result) -> list[str]:
    return [item.channel.id for item in result.ranked]


@pytest.mark.req("FR-2.2", "FR-2.4", "IF-SW-1.3")
def test_happy_path_returns_ten_with_at_most_3_searches_and_no_write(db: Database, clock) -> None:
    provider = FixtureYouTubeProvider(data())
    result = run(provider, db, clock)
    assert len(result.ranked) == 10
    assert 1 <= provider.count("search_videos") <= 3
    assert provider.count("search_channels") == 0  # videos are searched, not channels (ADR-0012)
    assert provider.write_count == 0
    scores = [item.score for item in result.ranked]
    assert scores == sorted(scores, reverse=True)
    for item in result.ranked:
        assert 0.0 <= item.score <= 1.0


@pytest.mark.req("FR-2.5")
def test_the_seed_never_appears_in_the_results(db: Database, clock) -> None:
    result = run(FixtureYouTubeProvider(data()), db, clock)
    assert SEED not in ids(result)


@pytest.mark.req("FR-2.5")
def test_channels_youtube_no_longer_returns_are_left_out_and_counted(db: Database, clock) -> None:
    payload = data(candidates=6)
    payload["channels"] = [c for c in payload["channels"] if c["id"] not in (cid(3), cid(5))]
    result = run(FixtureYouTubeProvider(payload), db, clock)
    assert cid(3) not in ids(result) and cid(5) not in ids(result)
    assert len(result.ranked) == 4
    assert result.excluded_count == 2


@pytest.mark.req("FR-2.4")
def test_fewer_candidates_than_the_limit_is_not_an_error(db: Database, clock) -> None:
    result = run(FixtureYouTubeProvider(data(candidates=4)), db, clock, limit=10)
    assert len(result.ranked) == 4


@pytest.mark.req("FR-2.4")
def test_limit_cuts_the_list(db: Database, clock) -> None:
    assert len(run(FixtureYouTubeProvider(data()), db, clock, limit=3).ranked) == 3


@pytest.mark.req("FR-2.3")
def test_same_input_gives_the_same_order(db: Database, clock) -> None:
    first = run(FixtureYouTubeProvider(data()), db, clock)
    second = run(FixtureYouTubeProvider(data()), db, clock)
    assert ids(first) == ids(second)


@pytest.mark.req("FR-2.2")
def test_a_seed_with_no_keywords_still_builds_a_pool_with_at_most_3_searches(
    db: Database, clock
) -> None:
    payload = data()
    payload["channels"][0] = make_channel(1, keywords=[])
    provider = FixtureYouTubeProvider(payload)
    result = run(provider, db, clock)
    assert result.ranked
    assert provider.count("search_videos") <= 3


@pytest.mark.req("FR-2.1")
def test_a_handle_is_resolved_then_the_seed_is_fetched(db: Database, clock) -> None:
    ref = parse_channel_ref("@samplechannel1")
    payload = data() | {"handles": {ref.value: SEED}}
    provider = FixtureYouTubeProvider(payload)
    result = run(provider, db, clock, ref)
    assert result.ranked
    assert provider.count("resolve_handle") == 1


@pytest.mark.req("FR-2.6")
def test_an_unknown_handle_is_unavailable_and_searches_nothing(db: Database, clock) -> None:
    provider = FixtureYouTubeProvider(data())
    with pytest.raises(YtIntelError) as caught:
        run(provider, db, clock, parse_channel_ref("@nobody"))
    assert caught.value.code is ErrorCode.RESOURCE_UNAVAILABLE
    assert provider.count("search_videos") == 0


@pytest.mark.req("FR-2.6")
def test_a_deleted_seed_is_unavailable_and_searches_nothing(db: Database, clock) -> None:
    provider = FixtureYouTubeProvider(data())
    with pytest.raises(YtIntelError) as caught:
        run(provider, db, clock, ChannelRef("id", cid(77)))
    assert caught.value.code is ErrorCode.RESOURCE_UNAVAILABLE
    assert provider.count("search_videos") == 0


@pytest.mark.req("FR-2.2")
def test_a_pool_with_no_results_returns_an_empty_list(db: Database, clock) -> None:
    payload = data() | {"default_search": []}
    result = run(FixtureYouTubeProvider(payload), db, clock)
    assert result.ranked == ()
    assert result.excluded_count == 0


@pytest.mark.req("FR-2.1", "FR-2.4", "SEC-2")
@pytest.mark.parametrize(
    ("ref", "limit"),
    [
        (ChannelRef("id", "abc"), 10),
        (ChannelRef("id", "https://youtube.com/channel/" + cid(1)), 10),
        (ChannelRef("handle", "  "), 10),
        (ChannelRef("id", SEED), 0),
        (ChannelRef("id", SEED), 51),
    ],
)
def test_bad_input_is_rejected_with_no_api_call_and_no_quota_used(
    db: Database, clock, ref: ChannelRef, limit: int
) -> None:
    ledger = SqliteQuotaLedger(db)
    provider = FixtureYouTubeProvider(data())
    with pytest.raises(YtIntelError) as caught:
        similar_channels.run(ref, limit=limit, provider=provider, ledger=ledger, clock=clock)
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
    similar_channels.run(ChannelRef("id", SEED), provider=provider, ledger=ledger, clock=clock)
    usage = ledger.usage(clock.now())
    estimate = cost_model.similar_channels()
    assert usage.searches_used == provider.count("search_videos") <= estimate.searches
    # the seed, its videos, the pool's videos and the pool's channels: 1 unit each
    assert usage.units_used == 4 <= estimate.units
