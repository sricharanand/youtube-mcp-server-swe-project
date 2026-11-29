"""preview_playlist service (FR-5.1, FR-5.2, FR-5.6, AUTH-7, SEC-6, DATA-4, ADR-0009)."""

import hashlib
from datetime import datetime
from typing import Any

import pytest

from ytintel.adapters.storage import Database, SqliteQuotaLedger
from ytintel.adapters.youtube.fixture_provider import FixtureYouTubeProvider
from ytintel.domain.errors import ErrorCode, YtIntelError
from ytintel.domain.models import (
    LedgerEntry,
    PendingPreview,
    PlaylistConstraints,
    QuotaBucket,
    TokenStatus,
    VideoId,
)
from ytintel.services import playlist_preview

TOPIC = "linear algebra"


def vid(n: int) -> str:
    return f"vid{n:08d}"  # 11 characters, as FR-1.1 requires


def video(n: int, minutes: float = 10, title: str = "linear algebra lecture") -> dict[str, Any]:
    return {"id": vid(n), "title": title, "duration_seconds": int(minutes * 60)}


def constraints(
    total: int = 60,
    max_video: int = 20,
    topic: str = TOPIC,
    ids: tuple[str, ...] | None = None,
) -> PlaylistConstraints:
    return PlaylistConstraints(
        topic=topic,
        total_minutes=total,
        max_video_minutes=max_video,
        language="en",
        candidate_video_ids=None if ids is None else tuple(VideoId(i) for i in ids),
    )


class FakePreviews:
    """In-memory PreviewStore: records what was saved."""

    def __init__(self) -> None:
        self.saved: list[PendingPreview] = []

    def save(self, preview: PendingPreview) -> None:
        self.saved.append(preview)

    def get(self, token_hash: str) -> PendingPreview | None:
        return next((p for p in self.saved if p.token_hash == token_hash), None)

    def consume(self, token_hash: str, now: datetime) -> bool:
        return False

    def purge(self, now: datetime) -> int:
        return 0


def run(provider: FixtureYouTubeProvider, db: Database, clock, previews: FakePreviews, **kw):
    return playlist_preview.run(
        kw.pop("constraints", constraints()),
        provider=provider,
        ledger=SqliteQuotaLedger(db),
        previews=previews,
        clock=clock,
    )


def pool(count: int) -> dict[str, Any]:
    return {"videos": [video(n) for n in range(count)]}


@pytest.mark.req("FR-5.1", "FR-5.2", "IF-SW-1.5")
def test_search_path_builds_a_proposal_with_at_most_3_searches_and_no_write(
    db: Database, clock
) -> None:
    data = pool(8) | {"default_search": [vid(n) for n in range(8)]}
    provider = FixtureYouTubeProvider(data)
    previews = FakePreviews()
    result = run(provider, db, clock, previews)
    assert result.proposal.within_tolerance
    assert result.proposal.total_seconds == 3600
    assert provider.count("search_videos") == 3  # a small pool never reaches the early stop
    assert provider.write_count == 0


@pytest.mark.req("FR-5.1")
def test_searching_stops_early_once_the_pool_is_big_enough(db: Database, clock) -> None:
    data = pool(120) | {
        "searches": {
            TOPIC: [vid(n) for n in range(0, 50)],
            f"{TOPIC} tutorial": [vid(n) for n in range(50, 100)],
        }
    }
    provider = FixtureYouTubeProvider(data)
    run(provider, db, clock, FakePreviews())
    assert provider.count("search_videos") == 2
    assert provider.count("get_videos") == 1


@pytest.mark.req("FR-5.10", "ADR-0009")
def test_candidate_ids_use_no_search_and_one_lookup(db: Database, clock) -> None:
    ids = tuple(vid(n) for n in range(8))
    provider = FixtureYouTubeProvider(pool(8))
    result = run(provider, db, clock, FakePreviews(), constraints=constraints(ids=ids))
    assert result.proposal.total_seconds == 3600
    assert provider.count("search_videos") == 0
    assert provider.count("get_videos") == 1
    assert provider.write_count == 0


@pytest.mark.req("FR-5.10", "AUTH-7")
def test_candidate_ids_still_work_when_every_search_is_used_up(db: Database, clock) -> None:
    ledger = SqliteQuotaLedger(db)
    ledger.record(LedgerEntry(clock.now(), "t", "search.list", QuotaBucket.SEARCH, 100, "ok"))
    ids = tuple(vid(n) for n in range(8))
    provider = FixtureYouTubeProvider(pool(8))
    result = run(provider, db, clock, FakePreviews(), constraints=constraints(ids=ids))
    assert result.proposal.videos


@pytest.mark.req("AUTH-7")
def test_not_enough_searches_refuses_before_any_call(db: Database, clock) -> None:
    ledger = SqliteQuotaLedger(db)
    ledger.record(LedgerEntry(clock.now(), "t", "search.list", QuotaBucket.SEARCH, 98, "ok"))
    provider = FixtureYouTubeProvider(pool(8) | {"default_search": [vid(0)]})
    with pytest.raises(YtIntelError) as caught:
        run(provider, db, clock, FakePreviews())
    assert caught.value.code is ErrorCode.QUOTA_INSUFFICIENT
    assert provider.calls == []


@pytest.mark.req("AUTH-7", "IF-SW-1.5")
def test_a_search_run_is_charged_for_what_it_used(db: Database, clock) -> None:
    ledger = SqliteQuotaLedger(db)
    data = pool(8) | {"default_search": [vid(n) for n in range(8)]}
    provider = FixtureYouTubeProvider(data, ledger=ledger, clock=clock)
    playlist_preview.run(
        constraints(), provider=provider, ledger=ledger, previews=FakePreviews(), clock=clock
    )
    usage = ledger.usage(clock.now())
    assert (usage.searches_used, usage.units_used) == (3, 1)


@pytest.mark.req("SEC-6", "DATA-4")
def test_token_is_returned_once_and_only_its_hash_is_stored(db: Database, clock) -> None:
    ids = tuple(vid(n) for n in range(8))
    previews = FakePreviews()
    result = run(
        FixtureYouTubeProvider(pool(8)), db, clock, previews, constraints=constraints(ids=ids)
    )
    assert result.token is not None
    assert result.token not in repr(result)
    (saved,) = previews.saved
    assert saved.token_hash == hashlib.sha256(result.token.encode()).hexdigest()
    assert saved.token_hash != result.token
    assert saved.status is TokenStatus.ISSUED
    assert saved.video_ids == tuple(v.id for v in result.proposal.videos)
    assert saved.default_title == TOPIC
    assert saved.expires_at == result.expires_at
    assert (saved.expires_at - saved.created_at).total_seconds() == 600  # SEC-4


@pytest.mark.req("FR-5.6")
def test_nothing_qualifying_gives_no_proposal_and_no_token(db: Database, clock) -> None:
    data = {"videos": [video(n, minutes=40) for n in range(5)]}  # all longer than the 20 min cap
    ids = tuple(vid(n) for n in range(5))
    previews = FakePreviews()
    result = run(
        FixtureYouTubeProvider(data), db, clock, previews, constraints=constraints(ids=ids)
    )
    assert result.proposal.videos == ()
    assert result.proposal.excluded_count == 5
    assert result.token is None and result.expires_at is None
    assert previews.saved == []


@pytest.mark.req("FR-5.9", "ADR-0009")
def test_ids_youtube_did_not_return_count_as_excluded(db: Database, clock) -> None:
    ids = (vid(0), vid(1), vid(2), vid(98), vid(99))  # the last two do not exist
    result = run(
        FixtureYouTubeProvider(pool(3)),
        db,
        clock,
        FakePreviews(),
        constraints=constraints(total=30, ids=ids),
    )
    assert result.proposal.excluded_count == 2
    assert len(result.proposal.videos) == 3


@pytest.mark.req("FR-5.2")
def test_the_more_relevant_video_comes_first(db: Database, clock) -> None:
    data = {
        "videos": [
            video(0, minutes=30, title="pasta cooking basics"),
            video(1, minutes=30, title="linear algebra lecture"),
        ]
    }
    result = run(
        FixtureYouTubeProvider(data),
        db,
        clock,
        FakePreviews(),
        constraints=constraints(max_video = 60, ids=(vid(0), vid(1))),
    )
    assert [v.id for v in result.proposal.videos] == [vid(1), vid(0)]


@pytest.mark.req("FR-5.2")
def test_same_input_gives_the_same_proposal(db: Database, clock) -> None:
    ids = tuple(vid(n) for n in range(12))
    first = run(
        FixtureYouTubeProvider(pool(12)),
        db,
        clock,
        FakePreviews(),
        constraints=constraints(ids=ids),
    )
    second = run(
        FixtureYouTubeProvider(pool(12)),
        db,
        clock,
        FakePreviews(),
        constraints=constraints(ids=ids),
    )
    assert first.proposal == second.proposal
    assert first.token != second.token


@pytest.mark.req("FR-5.1", "SEC-2", "ADR-0009")
@pytest.mark.parametrize(
    "bad",
    [
        constraints(topic="!!! ???"),  # no words to search or score with
        constraints(total=0),
        constraints(max_video=0),
        constraints(ids=()),
        constraints(ids=tuple(vid(n) for n in range(51))),
        constraints(ids=("https://youtu.be/dQw4w9WgXcQ",)),  # bare IDs only
        constraints(ids=("short",)),
    ],
)
def test_bad_input_is_rejected_with_no_api_call_and_no_quota_used(
    db: Database, clock, bad: PlaylistConstraints
) -> None:
    ledger = SqliteQuotaLedger(db)
    provider = FixtureYouTubeProvider(pool(8) | {"default_search": [vid(0)]})
    previews = FakePreviews()
    with pytest.raises(YtIntelError) as caught:
        playlist_preview.run(bad, provider=provider, ledger=ledger, previews=previews, clock=clock)
    assert caught.value.code is ErrorCode.INVALID_INPUT
    assert provider.calls == []
    assert previews.saved == []
    usage = ledger.usage(clock.now())
    assert (usage.searches_used, usage.units_used) == (0, 0)
