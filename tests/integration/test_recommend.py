"""recommend_videos service (FR-3.1 to FR-3.6, AUTH-7, DATA-3, SEC-2)."""

from typing import Any

import pytest

from ytintel.adapters.storage import Database, SqliteQuotaLedger
from ytintel.adapters.youtube.fixture_provider import FixtureYouTubeProvider
from ytintel.domain import cost_model
from ytintel.domain.errors import ErrorCode, YtIntelError
from ytintel.domain.models import LedgerEntry, QuotaBucket
from ytintel.domain.recommender import InsufficientData, Recommendations
from ytintel.services import recommend

WHEN = "2026-06-01T00:00:00+00:00"


def vid(n: int) -> str:
    return f"fx{n:09d}"


def cid(n: int) -> str:
    return f"UCfixture{n:015d}"


def video(n: int, title: str, tags: tuple[str, ...] = ()) -> dict[str, Any]:
    return {"id": vid(n), "title": title, "tags": list(tags), "channel_id": cid(900 + n)}


def activity(*ns: int) -> list[dict[str, str]]:
    return [{"video_id": vid(n), "added_at": WHEN} for n in ns]


def subs(*ns: int) -> list[dict[str, str]]:
    return [{"channel_id": cid(n), "channel_title": f"S{n}", "subscribed_at": WHEN} for n in ns]


def data(*, liked: int = 10, playlists: bool = True, subscriptions: int = 5) -> dict[str, Any]:
    """10 liked (linear algebra), 2 playlists of 3 (calculus), 5 subscriptions, 12 candidates."""
    liked_ids = range(1, liked + 1)
    pl_a, pl_b = range(11, 14), range(14, 17)
    candidates = [video(100 + k, "matrices eigenvalues", ("linear algebra",)) for k in range(5)]
    candidates += [video(110 + k, "derivatives integrals") for k in range(4)]
    candidates += [video(120 + k, "pasta recipe") for k in range(3)]
    videos = [video(n, "matrices eigenvalues", ("linear algebra",)) for n in liked_ids]
    videos += [video(n, "derivatives integrals") for n in (*pl_a, *pl_b)]
    channels = [
        {"id": cid(n), "title": f"S{n}", "keywords": ["mathematics"], "subscriber_count": 5000}
        for n in range(21, 21 + subscriptions)
    ]
    return {
        "videos": videos + candidates,
        "channels": channels,
        "user": {
            "liked": activity(*liked_ids),
            "playlists": {"PLa": activity(*pl_a), "PLb": activity(*pl_b)} if playlists else {},
            "subscriptions": subs(*range(21, 21 + subscriptions)),
        },
        # three of the user's own liked videos appear in the search results
        "default_search": [vid(n) for n in (1, 2, 3)] + [v["id"] for v in candidates],
    }


def run(provider: FixtureYouTubeProvider, db: Database, clock, **kw: Any):
    return recommend.run(provider=provider, ledger=SqliteQuotaLedger(db), clock=clock, **kw)


@pytest.mark.req("FR-3.1", "FR-3.3", "FR-3.4", "FR-3.5")
def test_happy_path_ranks_new_videos_with_at_most_3_searches_and_no_write(
    db: Database, clock
) -> None:
    provider = FixtureYouTubeProvider(data())
    result = run(provider, db, clock)
    assert isinstance(result, Recommendations)
    assert provider.count("search_videos") <= 3
    assert provider.write_count == 0
    ids = [r.video.id for r in result.ranked]
    assert ids[:5] == sorted(ids[:5])  # the five exact matches tie and sort by ID
    assert {vid(1), vid(2), vid(3)}.isdisjoint(ids)  # liked videos are never recommended
    assert not {vid(120), vid(121), vid(122)} & set(ids)  # nothing in common with the profile
    assert result.excluded_count == 3
    assert all(r.matched_terms for r in result.ranked)


@pytest.mark.req("FR-3.1")
def test_all_three_sources_are_read(db: Database, clock) -> None:
    provider = FixtureYouTubeProvider(data())
    run(provider, db, clock)
    assert provider.count("liked_videos") == 1
    assert provider.count("my_playlists") == 1
    assert provider.count("playlist_items") == 2
    assert provider.count("subscriptions") == 1


@pytest.mark.req("FR-3.1")
def test_a_user_who_has_not_signed_in_gets_auth_required_and_no_other_data_call(
    db: Database, clock
) -> None:
    provider = FixtureYouTubeProvider(data())
    provider.fail_on("liked_videos", 1, ErrorCode.AUTH_REQUIRED)
    with pytest.raises(YtIntelError) as caught:
        run(provider, db, clock)
    assert caught.value.code is ErrorCode.AUTH_REQUIRED
    assert provider.count("my_playlists", "playlist_items", "subscriptions") == 0
    assert provider.count("get_videos", "get_channels", "search_videos") == 0


@pytest.mark.req("FR-3.6")
def test_three_items_return_the_count_and_make_no_search(db: Database, clock) -> None:
    provider = FixtureYouTubeProvider(data(liked=3, playlists=False, subscriptions=0))
    result = run(provider, db, clock)
    assert result == InsufficientData(3)
    assert provider.count("search_videos", "get_videos", "get_channels") == 0


@pytest.mark.req("FR-3.6")
def test_exactly_ten_items_are_enough(db: Database, clock) -> None:
    provider = FixtureYouTubeProvider(data(liked=10, playlists=False, subscriptions=0))
    assert isinstance(run(provider, db, clock), Recommendations)


@pytest.mark.req("FR-3.2")
def test_liked_videos_alone_are_enough_to_build_a_profile(db: Database, clock) -> None:
    provider = FixtureYouTubeProvider(data(liked=12, playlists=False, subscriptions=0))
    result = run(provider, db, clock)
    assert isinstance(result, Recommendations) and result.ranked


@pytest.mark.req("FR-3.3")
def test_a_profile_with_two_terms_still_finds_candidates_with_few_searches(
    db: Database, clock
) -> None:
    payload = data()
    for v in payload["videos"][:16]:  # the user's own videos
        v.update(title="algebra matrices", tags=[])
    payload["channels"] = []
    payload["user"]["subscriptions"] = []
    payload["user"]["playlists"] = {}
    payload["user"]["liked"] = activity(*range(1, 11))
    provider = FixtureYouTubeProvider(payload)
    result = run(provider, db, clock)
    assert isinstance(result, Recommendations)
    assert provider.count("search_videos") == 1


@pytest.mark.req("FR-3.4")
def test_same_input_gives_the_same_order(db: Database, clock) -> None:
    first = run(FixtureYouTubeProvider(data()), db, clock)
    second = run(FixtureYouTubeProvider(data()), db, clock)
    assert isinstance(first, Recommendations) and isinstance(second, Recommendations)
    assert [r.video.id for r in first.ranked] == [r.video.id for r in second.ranked]


@pytest.mark.req("FR-3.4")
def test_limit_cuts_the_list(db: Database, clock) -> None:
    result = run(FixtureYouTubeProvider(data()), db, clock, limit=2)
    assert isinstance(result, Recommendations) and len(result.ranked) == 2


@pytest.mark.req("FR-3.4", "SEC-2")
@pytest.mark.parametrize("limit", [0, 51, -1])
def test_a_bad_limit_is_rejected_with_no_call_and_no_quota_used(
    db: Database, clock, limit: int
) -> None:
    ledger = SqliteQuotaLedger(db)
    provider = FixtureYouTubeProvider(data())
    with pytest.raises(YtIntelError) as caught:
        recommend.run(limit=limit, provider=provider, ledger=ledger, clock=clock)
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
        recommend.run(provider=provider, ledger=ledger, clock=clock)
    assert caught.value.code is ErrorCode.QUOTA_INSUFFICIENT
    assert provider.calls == []


@pytest.mark.req("AUTH-7", "PERF-2")
def test_a_run_stays_within_the_estimate(db: Database, clock) -> None:
    ledger = SqliteQuotaLedger(db)
    provider = FixtureYouTubeProvider(data(), ledger=ledger, clock=clock)
    recommend.run(provider=provider, ledger=ledger, clock=clock)
    usage = ledger.usage(clock.now())
    estimate = cost_model.recommend()
    assert usage.searches_used == provider.count("search_videos") <= estimate.searches
    assert 0 < usage.units_used <= estimate.units


@pytest.mark.req("FR-3.1")
def test_a_playlist_deleted_mid_read_is_skipped(db: Database, clock) -> None:
    provider = FixtureYouTubeProvider(data(), ledger=SqliteQuotaLedger(db), clock=clock)
    provider.fail_on("playlist_items", 1, ErrorCode.RESOURCE_UNAVAILABLE)
    result = run(provider, db, clock)

    assert isinstance(result, Recommendations)
    assert result.activity_count == 10 + 3 + 5  # liked, the surviving playlist, subscriptions
    assert provider.count("playlist_items") == 2
