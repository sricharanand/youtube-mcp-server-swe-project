"""The MCP interface itself, end to end (#90, TQ-3): IF-SW-1, IF-SW-2, IF-SW-3, IF-SW-5.

Every call goes through an MCP client (tools/list, tools/call) against the fixture
provider. The FR-by-FR tests live next to this file: test_read_tools.py (FR-1 to FR-3),
test_analyse_engagement_tool.py (FR-4), test_preview_playlist_tool.py and
test_create_playlist_tool.py (FR-5), test_negative.py (TQ-4), test_stdio.py (IF-COM-1).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import anyio
import jsonschema
import pytest
from mcp import Client

from ytintel.adapters.storage import Database, SqlitePreviewStore, SqliteQuotaLedger
from ytintel.adapters.youtube.fixture_provider import FixtureYouTubeProvider
from ytintel.container import Container, use_container
from ytintel.domain.errors import ErrorCode
from ytintel.server import app

SCHEMAS = Path(__file__).resolve().parents[2] / "schemas"
TABLE_3_3_A = [
    "find_similar_videos",
    "find_similar_channels",
    "recommend_videos",
    "analyse_engagement",
    "preview_playlist",
    "create_playlist",
    "get_quota_status",
]
SEED = "seedvideo01"
CHANNEL = "UC" + "a" * 22
OTHER = "UC" + "b" * 22


def vid(n: int) -> str:
    return f"vid{n:08d}"


@pytest.fixture
def deps(db: Database, clock) -> Container:
    ledger = SqliteQuotaLedger(db)
    videos = [
        {
            "id": vid(n),
            "title": "linear algebra lecture",
            "channel_id": OTHER,
            "channel_title": "Fixture Maths",
            "duration_seconds": 600,
        }
        for n in range(12)
    ]
    liked = [{"video_id": vid(n), "added_at": "2026-10-05T00:00:00+00:00"} for n in range(10)]
    provider = FixtureYouTubeProvider(
        {
            "videos": [{"id": SEED, "title": "linear algebra", "channel_id": CHANNEL}, *videos],
            "channels": [
                {"id": CHANNEL, "title": "Seed", "keywords": ["algebra"]},
                {"id": OTHER, "title": "Other", "keywords": ["algebra"]},
            ],
            "handles": {"seedchannel": CHANNEL},
            "default_search": [v["id"] for v in videos],
            "categories": [{"id": "27", "title": "Education"}],
            "user": {"channel_id": CHANNEL, "liked": liked, "playlists": {}, "subscriptions": []},
        },
        ledger=ledger,
        clock=clock,
    )
    return Container(
        provider=provider,
        ledger=ledger,
        previews=SqlitePreviewStore(db),
        clock=clock,
        ensure_write_scope=lambda: None,
    )


def session(deps: Container, work):
    """Run `work(client)` in one MCP session and return what it returns."""

    async def go():
        async with Client(app.mcp) as client:
            return await work(client)

    with use_container(deps):
        return anyio.run(go)


def schema(tool: str, kind: str) -> dict[str, Any]:
    return json.loads((SCHEMAS / f"{tool}.{kind}.json").read_text(encoding="utf-8"))


# --------------------------------------------------------------------------- IF-SW-1, IF-SW-3


@pytest.mark.req("IF-SW-1", "IF-SW-3")
def test_tools_list_is_the_7_tools_in_table_order_every_time(deps):
    async def work(client):
        return [[t.name for t in (await client.list_tools()).tools] for _ in range(3)]

    first_session = session(deps, work)
    second_session = session(deps, work)  # a new connection, as after a restart
    for names in first_session + second_session:
        assert names == TABLE_3_3_A


@pytest.mark.req("IF-SW-1", "SEC-6")
def test_an_unknown_tool_is_invalid_input_with_no_api_call(deps):
    async def work(client):
        return await client.call_tool("delete_playlist", {"playlist_id": "PL1"})

    result = session(deps, work)
    assert result.is_error
    assert result.structured_content["code"] == "INVALID_INPUT"
    assert "delete_playlist" not in result.content[0].text
    assert deps.provider.calls == []


# --------------------------------------------------------------------------- IF-SW-2


@pytest.mark.req("IF-SW-2")
def test_published_schemas_are_the_ones_the_server_lists(deps):
    async def work(client):
        return (await client.list_tools()).tools

    def body(published: dict[str, Any]) -> dict[str, Any]:
        """export_schemas.py adds a $schema line and a readable title on top; the rest
        must match what the server lists, key for key."""
        return {k: v for k, v in published.items() if k not in {"$schema", "title"}}

    for tool in session(deps, work):
        assert body(tool.input_schema) == body(schema(tool.name, "input")), tool.name
        assert body(tool.output_schema) == body(schema(tool.name, "output")), tool.name


CALLS = [
    ("find_similar_videos", {"video": SEED}),
    ("find_similar_channels", {"channel": "@seedchannel"}),
    ("recommend_videos", {}),
    (
        "preview_playlist",
        {"topic": "linear algebra", "total_minutes": 60, "max_video_minutes": 20, "language": "en"},
    ),
    ("get_quota_status", {}),
]


@pytest.mark.req("IF-SW-2", "IF-UI-1")
@pytest.mark.parametrize(("tool", "arguments"), CALLS, ids=[c[0] for c in CALLS])
def test_every_result_validates_against_its_published_output_schema(deps, tool, arguments):
    async def work(client):
        return await client.call_tool(tool, arguments)

    result = session(deps, work)
    assert not result.is_error, result.content
    jsonschema.validate(result.structured_content, schema(tool, "output"))
    # IF-UI-1: a text block with the summary, then the same data as JSON.
    summary, _, data = result.content[0].text.partition("\n")
    assert summary
    assert json.loads(data) == result.structured_content


@pytest.mark.req("IF-SW-2", "FR-5.5")
def test_a_created_playlist_validates_against_its_output_schema(deps):
    async def work(client):
        preview = await client.call_tool("preview_playlist", CALLS[3][1])
        token = preview.structured_content["confirmation_token"]
        return await client.call_tool("create_playlist", {"confirmation_token": token})

    result = session(deps, work)
    assert not result.is_error, result.content
    jsonschema.validate(result.structured_content, schema("create_playlist", "output"))


# --------------------------------------------------------------------------- IF-SW-5


ERRORS = [
    ("find_similar_videos", {"video": "nope"}, "INVALID_INPUT"),
    ("find_similar_channels", {"channel": "@nobodyhere"}, "RESOURCE_UNAVAILABLE"),
    ("create_playlist", {"confirmation_token": "made-up"}, "CONFIRMATION_INVALID"),
]


@pytest.mark.req("IF-SW-5", "IF-UI-6", "QA-USE-1")
@pytest.mark.parametrize(("tool", "arguments", "expected"), ERRORS, ids=[e[2] for e in ERRORS])
def test_failures_are_error_results_with_code_message_and_next_step(
    deps, tool, arguments, expected
):
    async def work(client):
        return await client.call_tool(tool, arguments)

    result = session(deps, work)
    assert result.is_error  # a tool result, not a protocol error
    data = result.structured_content
    assert data["code"] == expected
    assert data["code"] in {c.value for c in ErrorCode}
    assert data["message"].strip()
    assert data["next_step"].strip()
    assert data["next_step"] in result.content[0].text
    assert "Traceback" not in result.content[0].text
