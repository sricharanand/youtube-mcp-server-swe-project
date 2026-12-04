"""Negative suite (#91, TQ-4, QA-USE-1): bad inputs and failing YouTube, through the MCP
interface. Each test asserts the error code *and* the call counts (0 API calls, 0 writes,
exactly 3 tries), not the wording.

Two worlds:
- `fixture`: FixtureYouTubeProvider, for failures named by our own error codes.
- `google`: the real GoogleYouTubeProvider over canned HTTP answers, for what Google
  actually sends (503s, quotaExceeded, forbidden, 401).

Overlapping engagement periods (FR-4.5) are covered with analyse_engagement in
tests/system/test_analyse_engagement_tool.py once that tool is wired.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import anyio
import httplib2
import pytest
from mcp import Client

from ytintel.adapters.storage import (
    Database,
    SqliteMetadataCache,
    SqlitePreviewStore,
    SqliteQuotaLedger,
)
from ytintel.adapters.youtube.fixture_provider import FixtureYouTubeProvider
from ytintel.adapters.youtube.google_provider import GoogleYouTubeProvider
from ytintel.container import Container, use_container
from ytintel.domain.errors import ErrorCode, YtIntelError
from ytintel.domain.models import LedgerEntry, QuotaBucket, Scope
from ytintel.server import app

API_KEY = "AIzaFAKE-key-for-tests-only"
SEED = "seedvideo01"
CHANNEL = "UCfixture000000000000009"


def vid(n: int) -> str:
    return f"vid{n:08d}"


def call(deps: Container, tool: str, arguments: dict[str, Any]):
    async def go():
        async with Client(app.mcp) as client:
            return await client.call_tool(tool, arguments)

    with use_container(deps):
        return anyio.run(go)


def code(result) -> str:
    assert result.is_error, result.content
    return result.structured_content["code"]


# --------------------------------------------------------------------------- worlds


class Fixture:
    def __init__(self, db: Database, clock, data: dict[str, Any] | None = None) -> None:
        self.clock = clock
        self.ledger = SqliteQuotaLedger(db)
        self.previews = SqlitePreviewStore(db)
        videos = [
            {"id": vid(n), "title": "linear algebra lecture", "duration_seconds": 600}
            for n in range(8)
        ]
        self.provider = FixtureYouTubeProvider(
            data
            or {
                "videos": [{"id": SEED, "title": "linear algebra"}, *videos],
                "default_search": [v["id"] for v in videos],
                "user": {"channel_id": CHANNEL},
            },
            ledger=self.ledger,
            clock=clock,
        )
        self.scope_check = lambda: None

    def deps(self) -> Container:
        return Container(
            provider=self.provider,
            ledger=self.ledger,
            previews=self.previews,
            clock=self.clock,
            ensure_write_scope=lambda: self.scope_check(),
        )

    def use(self, bucket: QuotaBucket, cost: int) -> None:
        method = "search.list" if bucket is QuotaBucket.SEARCH else "videos.list"
        self.ledger.record(LedgerEntry(self.clock.now(), "other", method, bucket, cost, "ok"))

    def token(self) -> str:
        result = call(
            self.deps(),
            "preview_playlist",
            {
                "topic": "linear algebra",
                "total_minutes": 80,
                "max_video_minutes": 20,
                "language": "en",
            },
        )
        assert not result.is_error, result.content
        return result.structured_content["confirmation_token"]


class FakeHttp:
    """Canned Google answers in order; once the queue is empty, an empty page."""

    def __init__(self) -> None:
        self.queue: list[tuple[int, Any]] = []
        self.requests: list[str] = []

    def add(self, body: Any, status: int = 200) -> None:
        self.queue.append((status, body))

    def error(self, status: int, reason: str) -> None:
        self.add({"error": {"code": status, "errors": [{"reason": reason}]}}, status)

    def request(self, uri: str, method: str = "GET", body: Any = None, **_: Any):
        self.requests.append(uri)
        status, payload = self.queue.pop(0) if self.queue else (200, {"items": []})
        return httplib2.Response({"status": status}), json.dumps(payload).encode()


class FakeAuth:
    def __init__(self) -> None:
        self.invalidated = 0

    def credentials_for(self, scope: Scope) -> object:
        return object()

    def invalidate(self) -> None:
        self.invalidated += 1


class Google:
    def __init__(self, db: Database, clock) -> None:
        self.http, self.auth = FakeHttp(), FakeAuth()
        self.ledger = SqliteQuotaLedger(db)
        self.provider = GoogleYouTubeProvider(
            api_key=lambda: API_KEY,
            auth=self.auth,
            ledger=self.ledger,
            clock=clock,
            cache=SqliteMetadataCache(db),
            http_factory=lambda _credentials: self.http,
            sleep=lambda _seconds: None,
        )
        self.deps = Container(
            provider=self.provider,
            ledger=self.ledger,
            previews=SqlitePreviewStore(db),
            clock=clock,
        )


def seed_item() -> dict[str, Any]:
    return {
        "id": SEED,
        "snippet": {
            "title": "linear algebra lecture",
            "description": "",
            "channelId": CHANNEL,
            "channelTitle": "C",
            "categoryId": "27",
            "publishedAt": "2026-01-02T03:04:05Z",
            "liveBroadcastContent": "none",
        },
        "contentDetails": {"duration": "PT10M"},
        "status": {"privacyStatus": "public"},
    }


@pytest.fixture
def fixture(db, clock) -> Fixture:
    return Fixture(db, clock)


@pytest.fixture
def google(db, clock) -> Google:
    return Google(db, clock)


# --------------------------------------------------------------------------- INVALID_INPUT


@pytest.mark.req("TQ-4", "SEC-2", "FR-1.1")
@pytest.mark.parametrize(
    "video",
    ["", "short", "https://evil.example/watch?v=seedvideo01", "javascript:alert(1)", "x" * 3000],
)
def test_bad_video_ids_cost_no_api_call(fixture, video):
    result = call(fixture.deps(), "find_similar_videos", {"video": video})
    assert code(result) == "INVALID_INPUT"
    assert result.structured_content["details"]["field"] == "video"
    assert video not in result.content[0].text or video == ""  # never echoed back
    assert fixture.provider.calls == []


@pytest.mark.req("TQ-4", "SEC-2", "FR-1.4", "FR-5.1")
@pytest.mark.parametrize(
    ("tool", "arguments", "field"),
    [
        ("find_similar_videos", {"video": SEED, "limit": 0}, "limit"),
        ("find_similar_videos", {"video": SEED, "limit": 51}, "limit"),
        ("find_similar_channels", {"channel": "@handle", "limit": 51}, "limit"),
        ("recommend_videos", {"limit": 51}, "limit"),
        (
            "preview_playlist",
            {"topic": "x", "total_minutes": 0, "max_video_minutes": 5, "language": "en"},
            "total_minutes",
        ),
        (
            "preview_playlist",
            {"topic": "x" * 201, "total_minutes": 60, "max_video_minutes": 5, "language": "en"},
            "topic",
        ),
        (
            "preview_playlist",
            {"total_minutes": 60, "max_video_minutes": 5, "language": "en"},
            "topic",
        ),
        ("create_playlist", {"confirmation_token": "t", "visibility": "public"}, "arguments"),
    ],
)
def test_limits_are_enforced_before_any_call(fixture, tool, arguments, field):
    result = call(fixture.deps(), tool, arguments)
    assert code(result) == "INVALID_INPUT"
    assert result.structured_content["details"]["field"] == field
    assert fixture.provider.calls == []


# --------------------------------------------------------------------------- RESOURCE_UNAVAILABLE


@pytest.mark.req("TQ-4", "FR-1.6")
def test_a_private_video_stops_before_any_search(db, clock):
    world = Fixture(db, clock, {"videos": [{"id": SEED, "is_public": False}]})
    result = call(world.deps(), "find_similar_videos", {"video": SEED})
    assert code(result) == "RESOURCE_UNAVAILABLE"
    assert world.provider.count("search_videos") == 0


# --------------------------------------------------------------------------- Google failures


@pytest.mark.req("TQ-4", "AUTH-8")
def test_quota_exceeded_from_google_is_not_retried(google):
    google.http.error(403, "quotaExceeded")
    result = call(google.deps, "find_similar_videos", {"video": SEED})
    assert code(result) == "QUOTA_EXCEEDED"
    assert "reset_at" in result.structured_content["details"]
    assert len(google.http.requests) == 1


@pytest.mark.req("TQ-4", "AUTH-8")
def test_forbidden_is_not_mistaken_for_quota(google):
    google.http.error(403, "forbidden")
    result = call(google.deps, "find_similar_videos", {"video": SEED})
    assert code(result) not in {"QUOTA_EXCEEDED", "QUOTA_INSUFFICIENT"}
    assert code(result) == "INTERNAL_ERROR"
    assert len(google.http.requests) == 1


@pytest.mark.req("TQ-4", "QA-REL-1")
def test_two_503s_then_ok_succeeds_after_exactly_3_tries(google):
    google.http.error(503, "backendError")
    google.http.error(503, "backendError")
    google.http.add({"items": [seed_item()]})
    result = call(google.deps, "find_similar_videos", {"video": SEED})
    assert not result.is_error, result.content
    seed_lookups = [u for u in google.http.requests[:3] if "/videos?" in u]
    assert len(seed_lookups) == 3


@pytest.mark.req("TQ-4", "QA-REL-1")
def test_three_503s_give_upstream_error_after_exactly_3_tries(google):
    for _ in range(3):
        google.http.error(503, "backendError")
    result = call(google.deps, "find_similar_videos", {"video": SEED})
    assert code(result) == "UPSTREAM_ERROR"
    assert len(google.http.requests) == 3


@pytest.mark.req("TQ-4", "AUTH-4", "FR-3.1")
def test_an_expired_sign_in_is_auth_required_after_one_call(google):
    google.http.error(401, "authError")
    result = call(google.deps, "recommend_videos", {})
    assert code(result) == "AUTH_REQUIRED"
    assert len(google.http.requests) == 1  # the liked list; no other data call
    assert google.auth.invalidated == 1


# --------------------------------------------------------------------------- quota pre-flight


@pytest.mark.req("TQ-4", "AUTH-7")
def test_98_searches_used_refuses_a_3_search_request_with_no_call(fixture):
    fixture.use(QuotaBucket.SEARCH, 98)
    result = call(fixture.deps(), "find_similar_videos", {"video": SEED})
    assert code(result) == "QUOTA_INSUFFICIENT"
    assert result.structured_content["details"]["remaining"] == 2
    assert fixture.provider.calls == []


@pytest.mark.req("TQ-4", "FR-5.8")
def test_too_little_quota_for_the_playlist_writes_nothing(fixture):
    token = fixture.token()
    usage = fixture.ledger.usage(fixture.clock.now())
    fixture.use(QuotaBucket.UNITS, usage.units_remaining - 449)  # 8 videos need 451
    before = len(fixture.provider.calls)
    result = call(fixture.deps(), "create_playlist", {"confirmation_token": token})
    assert code(result) == "QUOTA_INSUFFICIENT"
    assert len(fixture.provider.calls) == before
    assert fixture.provider.write_count == 0


# --------------------------------------------------------------------------- create_playlist


@pytest.mark.req("TQ-4", "SAFE-3")
def test_a_made_up_token_writes_nothing(fixture):
    fixture.token()
    result = call(fixture.deps(), "create_playlist", {"confirmation_token": "made-up-token"})
    assert code(result) == "CONFIRMATION_INVALID"
    assert fixture.provider.write_count == 0


@pytest.mark.req("TQ-4", "AUTH-2")
def test_declining_write_access_writes_nothing(fixture):
    token = fixture.token()

    def declined() -> None:
        raise YtIntelError(ErrorCode.INSUFFICIENT_SCOPE, case="not_granted")

    fixture.scope_check = declined
    result = call(fixture.deps(), "create_playlist", {"confirmation_token": token})
    assert code(result) == "INSUFFICIENT_SCOPE"
    assert fixture.provider.write_count == 0


@pytest.mark.req("TQ-4", "FR-5.7")
def test_no_channel_writes_nothing(db, clock):
    world = Fixture(db, clock)
    world.provider = FixtureYouTubeProvider(
        {
            "videos": [
                {"id": vid(n), "title": "linear algebra", "duration_seconds": 600} for n in range(8)
            ],
            "default_search": [vid(n) for n in range(8)],
            "user": {"channel_id": None},
        },
        ledger=world.ledger,
        clock=clock,
    )
    result = call(world.deps(), "create_playlist", {"confirmation_token": world.token()})
    assert code(result) == "NO_CHANNEL"
    assert world.provider.write_count == 0


@pytest.mark.req("TQ-4", "SAFE-4")
def test_the_5th_of_8_inserts_failing_stops_at_4(fixture):
    token = fixture.token()
    fixture.provider.fail_on("insert_playlist_item", 5, ErrorCode.UPSTREAM_ERROR)
    result = call(fixture.deps(), "create_playlist", {"confirmation_token": token})
    data = result.structured_content
    assert len(data["added"]) == 4
    assert len(data["failed"]) == 1
    assert fixture.provider.count("insert_playlist_item") == 5  # no retry, no more writes


# --------------------------------------------------------------------------- INTERNAL_ERROR


@pytest.mark.req("TQ-4", "QA-USE-1", "SEC-6")
def test_a_crash_is_internal_error_and_leaks_nothing(fixture, monkeypatch):
    def boom(*_args: Any, **_kwargs: Any):
        raise RuntimeError(f"stack detail with {API_KEY}")

    monkeypatch.setattr(fixture.provider, "get_videos", boom)
    result = call(fixture.deps(), "find_similar_videos", {"video": SEED})
    assert code(result) == "INTERNAL_ERROR"
    text = result.content[0].text + json.dumps(result.structured_content)
    assert API_KEY not in text
    assert "stack detail" not in text


# --------------------------------------------------------------------------- coverage


@pytest.mark.req("TQ-4", "QA-USE-1")
def test_every_error_code_is_triggered_in_this_suite():
    source = Path(__file__).read_text(encoding="utf-8")
    missing = [c.value for c in ErrorCode if f'== "{c.value}"' not in source]
    assert missing == []
