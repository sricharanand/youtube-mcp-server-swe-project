"""GoogleYouTubeProvider against canned HTTP responses (TQ-2): no network, real client."""

import json
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import httplib2
import pytest

from ytintel.adapters.storage import Database, SqliteMetadataCache, SqliteQuotaLedger
from ytintel.adapters.youtube.google_provider import GoogleYouTubeProvider
from ytintel.domain.errors import ErrorCode, YtIntelError
from ytintel.domain.models import ChannelId, PlaylistId, Scope, VideoId
from ytintel.observability.logging import tool_call

API_KEY = "AIzaFAKE-key-for-tests-only"


class FakeHttp:
    """Answers requests in order and remembers them."""

    def __init__(self) -> None:
        self.queue: list[tuple[int, Any]] = []
        self.requests: list[tuple[str, str, Any]] = []

    def add(self, body: Any = None, status: int = 200) -> None:
        self.queue.append((status, body if body is not None else {}))

    def error(self, status: int, reason: str) -> None:
        self.add({"error": {"code": status, "errors": [{"reason": reason}]}}, status)

    def request(self, uri: str, method: str = "GET", body: Any = None, **_: Any):
        self.requests.append((method, uri, body))
        status, payload = self.queue.pop(0)
        return httplib2.Response({"status": status}), json.dumps(payload).encode()

    def query(self, number: int = 0) -> dict[str, str]:
        return {k: v[0] for k, v in parse_qs(urlparse(self.requests[number][1]).query).items()}


class FakeAuth:
    def __init__(self) -> None:
        self.asked: list[Scope] = []
        self.invalidated = 0

    def credentials_for(self, scope: Scope) -> object:
        self.asked.append(scope)
        return object()

    def invalidate(self) -> None:
        self.invalidated += 1


@pytest.fixture
def http() -> FakeHttp:
    return FakeHttp()


@pytest.fixture
def auth() -> FakeAuth:
    return FakeAuth()


@pytest.fixture
def ledger(db: Database) -> SqliteQuotaLedger:
    return SqliteQuotaLedger(db)


@pytest.fixture
def provider(db, http, auth, ledger, clock) -> GoogleYouTubeProvider:
    return GoogleYouTubeProvider(
        api_key=lambda: API_KEY,
        auth=auth,
        ledger=ledger,
        clock=clock,
        cache=SqliteMetadataCache(db),
        http_factory=lambda _credentials: http,
        sleep=lambda _seconds: None,
    )


def video_item(video_id: str) -> dict[str, Any]:
    return {
        "id": video_id,
        "snippet": {
            "title": "T",
            "description": "D",
            "tags": ["a"],
            "channelId": "UCfixture000000000000001",
            "channelTitle": "C",
            "categoryId": "27",
            "publishedAt": "2026-01-02T03:04:05Z",
            "liveBroadcastContent": "none",
            "defaultAudioLanguage": "en-US",
        },
        "contentDetails": {"duration": "PT4M59S"},
        "status": {"privacyStatus": "public"},
    }


ONE = [VideoId("vidfixture1")]


@pytest.mark.req("IF-SW-6", "AUTH-5", "SEC-5")
def test_public_reads_use_the_key_and_map_to_untrusted(provider, http, auth, ledger, clock):
    http.add({"items": [video_item("vidfixture1")]})
    [video] = provider.get_videos(ONE)
    assert http.query()["key"] == API_KEY
    assert auth.asked == []
    assert video.title.text == "T"
    assert video.duration_seconds == 299
    assert video.language == "en-US"
    assert video.is_public and not video.age_restricted
    assert ledger.usage(clock.now()).units_used == 1


@pytest.mark.req("DATA-1", "SEC-5")
def test_channels_carry_their_uploads_playlist(provider, http) -> None:
    channel_id = "UCfixture000000000000001"
    http.add(
        {
            "items": [
                {
                    "id": channel_id,
                    "snippet": {"title": "C", "description": "D"},
                    "statistics": {"subscriberCount": "52000", "videoCount": "40"},
                    "brandingSettings": {"channel": {"keywords": '"linear algebra" maths'}},
                    "contentDetails": {"relatedPlaylists": {"uploads": "UUfixture000000000000001"}},
                }
            ]
        }
    )
    [channel] = provider.get_channels([ChannelId(channel_id)])
    assert channel.uploads_playlist_id == "UUfixture000000000000001"
    assert [k.text for k in channel.keywords] == ["linear algebra", "maths"]
    assert "contentDetails" in http.query()["part"]


@pytest.mark.req("DATA-1")
def test_a_missing_uploads_playlist_falls_back_to_the_channel_id(provider, http) -> None:
    channel_id = "UCfixture000000000000002"
    http.add({"items": [{"id": channel_id, "snippet": {"title": "C", "description": ""}}]})
    [channel] = provider.get_channels([ChannelId(channel_id)])
    assert channel.uploads_playlist_id == "UUfixture000000000000002"


@pytest.mark.req("IF-SW-6")
def test_ids_are_batched_by_50(provider, http) -> None:
    ids = [VideoId(f"v{n:010d}") for n in range(120)]
    for start in (0, 50, 100):
        http.add({"items": [video_item(i) for i in ids[start : start + 50]]})
    assert [v.id for v in provider.get_videos(ids)] == ids
    assert len(http.requests) == 3


@pytest.mark.req("DATA-2", "PERF-2")
def test_a_cached_video_costs_nothing(provider, http, ledger, clock) -> None:
    http.add({"items": [video_item("vidfixture1")]})
    provider.get_videos(ONE)
    provider.get_videos(ONE)
    assert len(http.requests) == 1
    assert ledger.usage(clock.now()).units_used == 1


@pytest.mark.req("DATA-2", "DATA-3")
def test_user_activity_lookups_are_never_cached(provider, http, db, clock) -> None:
    for _ in range(2):
        http.add({"items": [video_item("vidfixture1")]})
        provider.get_videos(ONE, cacheable=False)
    assert len(http.requests) == 2
    assert SqliteMetadataCache(db).get_videos(ONE, clock.now()) == {}


@pytest.mark.req("IF-SW-7", "QA-OBS-1")
def test_search_goes_to_its_own_bucket_under_the_tool_name(provider, http, ledger, clock, db):
    http.add({"items": [{"id": {"videoId": "vidfixture1"}}]})
    with tool_call("find_similar_videos") as call:
        assert provider.search_videos("algebra", language="en-GB") == ["vidfixture1"]
    assert http.query()["relevanceLanguage"] == "en"
    assert (call.searches, call.units) == (1, 0)
    assert ledger.usage(clock.now()).searches_used == 1
    with db.connect() as conn:
        row = conn.execute("SELECT tool, method, outcome FROM quota_ledger").fetchone()
    assert row == ("find_similar_videos", "search.list", "ok")


@pytest.mark.req("QA-REL-1")
def test_reads_retry_on_5xx_then_succeed(provider, http, ledger, clock) -> None:
    http.error(503, "backendError")
    http.error(503, "backendError")
    http.add({"items": []})
    assert provider.get_videos(ONE) == []
    assert len(http.requests) == 3
    assert ledger.usage(clock.now()).units_used == 3  # every attempt is charged


@pytest.mark.req("QA-REL-1")
def test_three_5xx_answers_give_upstream_error(provider, http) -> None:
    for _ in range(3):
        http.error(500, "backendError")
    with pytest.raises(YtIntelError) as caught:
        provider.get_videos(ONE)
    assert caught.value.code is ErrorCode.UPSTREAM_ERROR
    assert len(http.requests) == 3


@pytest.mark.req("AUTH-8", "SEC-6")
@pytest.mark.parametrize(
    ("status", "reason", "code"),
    [
        (403, "quotaExceeded", ErrorCode.QUOTA_EXCEEDED),
        (429, "quotaExceeded", ErrorCode.QUOTA_EXCEEDED),
        (403, "forbidden", ErrorCode.INTERNAL_ERROR),
        (403, "insufficientPermissions", ErrorCode.INSUFFICIENT_SCOPE),
        (401, "", ErrorCode.AUTH_REQUIRED),
        # Seen for real in spike S4: a wrong API key, and a bad region code.
        (400, "badRequest", ErrorCode.INTERNAL_ERROR),
        (400, "invalidRegionCode", ErrorCode.INTERNAL_ERROR),
    ],
)
def test_errors_are_mapped_by_reason_without_retry(provider, http, status, reason, code):
    http.error(status, reason)
    with pytest.raises(YtIntelError) as caught:
        provider.get_videos(ONE)
    assert caught.value.code is code
    assert len(http.requests) == 1
    # Google's exception, which holds the URL with the API key, is not chained.
    assert caught.value.__cause__ is None and caught.value.__suppress_context__
    assert API_KEY not in repr(caught.value) + repr(caught.value.details)
    if code is ErrorCode.QUOTA_EXCEEDED:
        assert caught.value.details == {"reset_at": "2026-11-29T08:00:00Z"}


@pytest.mark.req("FR-5.7")
def test_no_channel_reads_as_empty(provider, http) -> None:
    http.error(401, "youtubeSignupRequired")
    assert provider.my_channel_id() is None
    http.error(401, "youtubeSignupRequired")
    assert provider.subscriptions() == []


@pytest.mark.req("AUTH-4")
def test_a_rejected_sign_in_is_forgotten(provider, http, auth) -> None:
    http.error(401, "authError")
    with pytest.raises(YtIntelError):
        provider.subscriptions()
    assert auth.invalidated == 1


@pytest.mark.req("FR-3.1", "AUTH-5")
def test_liked_videos_pages_are_capped(provider, http, auth) -> None:
    http.add({"items": [{"contentDetails": {"relatedPlaylists": {"likes": "LLfixture"}}}]})
    snippet = {"resourceId": {"videoId": "vidfixture1"}, "publishedAt": "2026-05-01T00:00:00Z"}
    for _ in range(10):
        http.add({"items": [{"snippet": snippet}], "nextPageToken": "more"})
    assert len(provider.liked_videos()) == 4  # MAX_LIKED_PAGES
    assert len(http.requests) == 5
    assert set(auth.asked) == {Scope.READONLY}


@pytest.mark.req("FR-4.6")
def test_a_short_capped_read_with_a_page_left_is_reported(provider, http) -> None:
    """Pages can hold fewer than 50 rows, so only the leftover page token says more exists."""
    from ytintel.observability.context import watch_truncation

    http.add({"items": [{"contentDetails": {"relatedPlaylists": {"likes": "LLfixture"}}}]})
    snippet = {"resourceId": {"videoId": "vidfixture1"}, "publishedAt": "2026-05-01T00:00:00Z"}
    for _ in range(4):
        http.add({"items": [{"snippet": snippet}], "nextPageToken": "more"})
    http.add({"items": [{"snippet": {}}]})  # subscriptions: one page, a row without an ID
    with watch_truncation() as cut:
        assert len(provider.liked_videos()) == 4
        assert provider.subscriptions() == []
    assert cut == {"liked_videos"}


@pytest.mark.req("SAFE-2", "FR-5.5", "AUTH-2")
def test_playlists_are_always_private_and_need_write_access(provider, http, auth, ledger, clock):
    http.add({"id": "PLfixture000000001"})
    http.add({})
    playlist = provider.insert_playlist("Title", "Description")
    provider.insert_playlist_item(playlist, VideoId("vidfixture1"), 0)
    assert json.loads(http.requests[0][2])["status"] == {"privacyStatus": "private"}
    assert json.loads(http.requests[1][2])["snippet"]["position"] == 0
    assert auth.asked == [Scope.FORCE_SSL, Scope.FORCE_SSL]
    assert ledger.usage(clock.now()).units_used == 100


@pytest.mark.req("SAFE-4")
def test_writes_are_never_retried(provider, http) -> None:
    http.error(503, "backendError")
    with pytest.raises(YtIntelError) as caught:
        provider.insert_playlist_item(PlaylistId("PLx"), VideoId("vidfixture1"), 4)
    assert caught.value.code is ErrorCode.UPSTREAM_ERROR
    assert len(http.requests) == 1


@pytest.mark.req("SAFE-1", "BR-5")
def test_no_update_or_delete_call_exists_in_the_adapter() -> None:
    folder = Path(__file__).parents[2] / "src" / "ytintel" / "adapters" / "youtube"
    source = (folder / "google_provider.py").read_text(encoding="utf-8")
    assert ".delete(" not in source and ").update(" not in source
    assert source.count(".insert(") == 2


@pytest.mark.req("AUTH-7", "FR-1.2")
@pytest.mark.parametrize("query", ["", "   ", "\n\t"])
def test_a_blank_search_query_costs_nothing(provider, http, ledger, clock, query) -> None:
    """Spike S4: YouTube answers q="" with 50 arbitrary videos, so we refuse before calling."""
    for search in (provider.search_videos, provider.search_channels):
        with pytest.raises(YtIntelError) as caught:
            search(query)
        assert caught.value.code is ErrorCode.INVALID_INPUT
    assert http.requests == []
    assert ledger.usage(clock.now()).searches_used == 0
