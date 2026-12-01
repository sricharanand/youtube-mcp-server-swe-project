"""Profile, candidate queries and ranking for recommendations (FR-3.2 to FR-3.5)."""

from datetime import UTC, datetime

import pytest

from ytintel.domain.models import Channel, ChannelId, PlaylistId, Untrusted, Video, VideoId
from ytintel.domain.recommender import (
    LIKED,
    PLAYLISTS,
    SUBSCRIPTIONS,
    candidate_queries,
    profile_terms,
    rank_recommendations,
    user_docs,
)


def video(n: int, title: str, tags: tuple[str, ...] = (), *, age_restricted: bool = False) -> Video:
    return Video(
        id=VideoId(f"fx{n:09d}"),
        title=Untrusted(title),
        description=Untrusted(""),
        tags=tuple(Untrusted(t) for t in tags),
        channel_id=ChannelId(f"UCfixture{n:015d}"),
        channel_title=Untrusted("Sample"),
        category_id="27",  # type: ignore[arg-type]
        duration_seconds=600,
        published_at=datetime(2026, 1, 1, tzinfo=UTC),
        language="en",
        is_public=True,
        age_restricted=age_restricted,
        live_status="none",
    )


def channel(n: int, keywords: tuple[str, ...]) -> Channel:
    return Channel(
        id=ChannelId(f"UCfixture{n:015d}"),
        title=Untrusted(""),
        description=Untrusted(""),
        keywords=tuple(Untrusted(k) for k in keywords),
        subscriber_count=1000,
        video_count=10,
        uploads_playlist_id=PlaylistId(f"UU{n:022d}"),
    )


LIKED_VIDEOS = [video(n, "matrices eigenvalues", ("linear algebra",)) for n in range(1, 11)]
PLAYLIST_VIDEOS = [video(n, "derivatives integrals") for n in range(11, 14)]
SUBS = [channel(n, ("mathematics",)) for n in range(21, 24)]
DOCS = user_docs(LIKED_VIDEOS, PLAYLIST_VIDEOS, SUBS)


@pytest.mark.req("FR-3.2")
def test_the_profile_is_led_by_the_most_heavily_weighted_source() -> None:
    terms = profile_terms(DOCS)
    assert len(terms) <= 20
    assert set(terms[:3]) <= {"matrices", "eigenvalues", "linear", "algebra", "linear_algebra"}
    assert "mathematics" in terms  # subscriptions still count, only less


@pytest.mark.req("FR-3.2")
def test_a_user_with_liked_videos_only_gets_a_profile_from_them() -> None:
    terms = profile_terms(user_docs(LIKED_VIDEOS, [], []))
    assert terms
    assert "derivatives" not in terms and "mathematics" not in terms


@pytest.mark.req("FR-3.2")
def test_no_items_give_an_empty_profile() -> None:
    assert profile_terms(user_docs([], [], [])) == []


@pytest.mark.req("FR-3.3")
@pytest.mark.parametrize(("terms", "queries"), [(9, 3), (12, 3), (5, 2), (3, 1), (2, 1), (0, 0)])
def test_queries_come_from_groups_of_three_terms_and_never_exceed_three(
    terms: int, queries: int
) -> None:
    result = candidate_queries([f"term{i}" for i in range(terms)])
    assert len(result) == queries
    assert all(q.text.strip() for q in result)
    if terms >= 3:
        assert result[0].text == "term0 term1 term2"


@pytest.mark.req("FR-3.3")
def test_joined_tag_terms_become_words_in_a_query() -> None:
    assert candidate_queries(["linear_algebra", "matrices"])[0].text == "linear algebra matrices"


def pool() -> list[Video]:
    return [
        video(100, "matrices eigenvalues explained", ("linear algebra",)),
        video(101, "matrices introduction"),
        video(102, "derivatives and integrals"),
        video(103, "pasta carbonara recipe"),
    ]


@pytest.mark.req("FR-3.4")
def test_best_match_first_and_every_reason_names_a_profile_term() -> None:
    result = rank_recommendations(DOCS, pool(), set())
    ids = [r.video.id for r in result.ranked]
    assert ids[0] == "fx000000100"
    assert "fx000000103" not in ids  # nothing in common with the profile
    terms = set(profile_terms(DOCS)) | {t.replace("_", " ") for t in profile_terms(DOCS)}
    for item in result.ranked:
        assert 0.0 < item.score <= 1.0
        assert 1 <= len(item.matched_terms) <= 2
        assert all(t.text in terms for t in item.matched_terms)
        assert item.source in (LIKED, PLAYLISTS, SUBSCRIPTIONS)
    assert result.ranked[0].source == LIKED
    by_id = {r.video.id: r for r in result.ranked}
    assert by_id["fx000000102"].source == PLAYLISTS  # derivatives come from the playlists
    assert [t.text for t in by_id["fx000000102"].matched_terms] == ["derivatives", "integrals"]


@pytest.mark.req("FR-3.5")
def test_liked_videos_are_never_recommended_and_are_counted() -> None:
    skip = {v.id for v in LIKED_VIDEOS[:3]}
    candidates = [*LIKED_VIDEOS[:3], *pool()]
    result = rank_recommendations(DOCS, candidates, skip)
    assert skip.isdisjoint(r.video.id for r in result.ranked)
    assert result.excluded_count == 3


@pytest.mark.req("FR-3.5")
def test_with_no_liked_videos_nothing_is_excluded() -> None:
    result = rank_recommendations(user_docs([], PLAYLIST_VIDEOS, []), pool(), set())
    assert result.excluded_count == 0


@pytest.mark.req("FR-3.4")
def test_limit_cuts_the_list_and_repeated_candidates_count_once() -> None:
    result = rank_recommendations(DOCS, [*pool(), *pool()], set(), limit=1)
    assert len(result.ranked) == 1


@pytest.mark.req("FR-3.4")
def test_same_input_gives_the_same_order_and_ties_break_by_video_id() -> None:
    twins = [video(n, "matrices eigenvalues", ("linear algebra",)) for n in (205, 203, 204)]
    first = rank_recommendations(DOCS, twins, set())
    second = rank_recommendations(DOCS, list(reversed(twins)), set())
    assert [r.video.id for r in first.ranked] == [r.video.id for r in second.ranked]
    assert [r.video.id for r in first.ranked] == [f"fx{n:09d}" for n in (203, 204, 205)]


@pytest.mark.req("FR-3.5")
def test_unsuitable_candidates_are_excluded_and_counted() -> None:
    restricted = video(300, "matrices eigenvalues", ("linear algebra",), age_restricted=True)
    result = rank_recommendations(DOCS, [restricted, *pool()], set())
    assert restricted.id not in [r.video.id for r in result.ranked]
    assert result.excluded_count == 1
