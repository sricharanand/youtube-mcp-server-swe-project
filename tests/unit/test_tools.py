"""Tool registration (IF-SW-1, IF-SW-3, IF-UI-8) and the argument middleware (SEC-2)."""

import dataclasses
import json
import re

import anyio
import pytest
from mcp import Client
from mcp.server import MCPServer

from ytintel.domain.errors import ErrorCode
from ytintel.server import app
from ytintel.server.errors import error_result
from ytintel.server.inputs import INPUT_MODELS
from ytintel.server.outputs import OUTPUT_MODELS
from ytintel.server.tools import (
    TOOL_SPECS,
    TOOLS_BY_NAME,
    build_tool,
    build_tools,
    validate_tool_call,
)

TABLE_3_3_A = [
    "find_similar_videos",
    "find_similar_channels",
    "recommend_videos",
    "analyse_engagement",
    "preview_playlist",
    "create_playlist",
    "get_quota_status",
]


def _list(server):
    async def go():
        async with Client(server) as client:
            return (await client.list_tools()).tools

    return anyio.run(go)


def _call(server, name, arguments):
    async def go():
        async with Client(server) as client:
            return await client.call_tool(name, arguments)

    return anyio.run(go)


def _spy_server(name):
    """A server with one tool whose handler records what it was called with.

    It answers with an error result, which the SDK doesn't check against the output
    schema, so the spy works for every tool.
    """
    calls = []

    def handler(_ctx, args):
        calls.append(args)
        return error_result(ErrorCode.INTERNAL_ERROR)

    spec = dataclasses.replace(TOOLS_BY_NAME[name], handler=handler)
    server = MCPServer("spy", tools=[build_tool(spec)], middleware=[validate_tool_call])
    return server, calls


# --------------------------------------------------------------------------- tools/list


@pytest.mark.req("IF-SW-1", "IF-SW-3")
def test_tools_list_has_exactly_the_7_tools_in_table_order():
    assert [tool.name for tool in _list(app.mcp)] == TABLE_3_3_A


@pytest.mark.req("IF-SW-3")
def test_order_is_the_same_on_every_call_and_after_a_restart():
    first = [tool.name for tool in _list(app.mcp)]
    again = [tool.name for tool in _list(app.mcp)]
    restarted = MCPServer("ytintel", tools=build_tools(), middleware=[validate_tool_call])
    assert first == again == [tool.name for tool in _list(restarted)]


@pytest.mark.req("IF-SW-1")
def test_specs_and_input_models_cover_the_same_tools_in_the_same_order():
    assert [spec.name for spec in TOOL_SPECS] == list(INPUT_MODELS) == TABLE_3_3_A


def _sentences(text):
    return [part for part in re.split(r"(?<=[.!?])\s+", text.strip()) if part]


@pytest.mark.req("IF-UI-8")
@pytest.mark.parametrize("spec", TOOL_SPECS, ids=lambda spec: spec.name)
def test_every_tool_has_a_title_and_a_description_of_at_most_2_sentences(spec):
    assert spec.title.strip()
    assert 1 <= len(_sentences(spec.description)) <= 2
    assert spec.description.rstrip().endswith(".")


@pytest.mark.req("IF-UI-8")
def test_tools_list_publishes_the_titles_and_descriptions():
    published = {tool.name: (tool.title, tool.description) for tool in _list(app.mcp)}
    assert published == {spec.name: (spec.title, spec.description) for spec in TOOL_SPECS}


@pytest.mark.req("IF-UI-8", "SAFE-1")
def test_create_playlist_says_it_changes_the_account_and_needs_confirmation():
    description = TOOLS_BY_NAME["create_playlist"].description.lower()
    assert "changes the user's youtube account" in description
    assert "only after the user has confirmed the preview" in description


@pytest.mark.req("SAFE-1")
def test_only_create_playlist_is_not_read_only():
    writers = [tool.name for tool in _list(app.mcp) if not tool.annotations.read_only_hint]
    assert writers == ["create_playlist"]
    create = next(tool for tool in _list(app.mcp) if tool.name == "create_playlist")
    assert create.annotations.destructive_hint is False


@pytest.mark.req("IF-SW-2")
def test_published_input_schemas_are_the_input_models():
    for tool in _list(app.mcp):
        assert tool.input_schema == INPUT_MODELS[tool.name].model_json_schema()
        assert tool.input_schema["additionalProperties"] is False


@pytest.mark.req("IF-SW-2")
def test_every_tool_publishes_its_output_schema():
    for tool in _list(app.mcp):
        assert set(tool.output_schema["properties"]) == set(OUTPUT_MODELS[tool.name].model_fields)


# --------------------------------------------------------------------------- middleware


@pytest.mark.req("IF-SW-1", "SEC-6")
def test_unknown_tool_is_invalid_input_and_its_name_is_not_repeated():
    result = _call(app.mcp, "delete_all_playlists", {})
    assert result.is_error
    assert result.structured_content["code"] == "INVALID_INPUT"
    assert result.structured_content["details"]["field"] == "name"
    assert "delete_all_playlists" not in result.content[0].text + json.dumps(
        result.structured_content
    )


@pytest.mark.req("SEC-2", "IF-UI-6")
@pytest.mark.parametrize(
    "arguments, field",
    [
        ({"video": "abcdefghijk", "limit": 51}, "limit"),
        ({"video": "abcdefghijk", "limit": "5"}, "limit"),
        ({"limit": 5}, "video"),
        ({"video": "abcdefghijk", "visibility": "public"}, "arguments"),
    ],
)
def test_bad_arguments_get_our_invalid_input_and_never_reach_the_tool(arguments, field):
    server, calls = _spy_server("find_similar_videos")
    result = _call(server, "find_similar_videos", arguments)
    assert result.is_error
    assert result.structured_content["code"] == "INVALID_INPUT"
    assert result.structured_content["details"]["field"] == field
    assert "Error executing tool" not in result.content[0].text  # not the SDK's own text
    assert calls == []  # so 0 API calls


@pytest.mark.req("SEC-2")
def test_rejected_value_is_not_repeated():
    server, _ = _spy_server("preview_playlist")
    secret_topic = "x" * 201
    result = _call(
        server,
        "preview_playlist",
        {"topic": secret_topic, "total_minutes": 60, "max_video_minutes": 10, "language": "en"},
    )
    assert result.structured_content["details"] == {
        "field": "topic",
        "limit": 200,
        "accepted": "text of 1 to 200 characters",
    }
    assert secret_topic not in result.content[0].text


@pytest.mark.req("SEC-2")
def test_valid_arguments_reach_the_tool_after_our_checks():
    server, calls = _spy_server("preview_playlist")
    result = _call(
        server,
        "preview_playlist",
        {
            "topic": "  linear algebra  ",
            "total_minutes": 60,
            "max_video_minutes": 10,
            "language": "en",
            "candidate_video_ids": ["abcdefghijk", "bcdefghijkl", "abcdefghijk"],
        },
    )
    assert result.structured_content["code"] == "INTERNAL_ERROR"  # the spy's own answer
    (args,) = calls
    assert args.topic == "linear algebra"
    assert args.candidate_video_ids == ["abcdefghijk", "bcdefghijkl"]


@pytest.mark.req("SEC-2")
def test_defaults_apply_when_an_argument_is_left_out():
    server, calls = _spy_server("find_similar_videos")
    _call(server, "find_similar_videos", {"video": "abcdefghijk"})
    assert calls[0].limit == 10


@pytest.mark.req("IF-UI-6")
@pytest.mark.parametrize("name", TABLE_3_3_A[:-1])
def test_tools_not_wired_yet_answer_internal_error(name):
    valid = {
        "find_similar_videos": {"video": "abcdefghijk"},
        "find_similar_channels": {"channel": "@fixturehandle"},
        "recommend_videos": {},
        "analyse_engagement": {},
        "preview_playlist": {
            "topic": "t",
            "total_minutes": 60,
            "max_video_minutes": 10,
            "language": "en",
        },
        "create_playlist": {"confirmation_token": "fake-token"},
    }
    result = _call(app.mcp, name, valid[name])
    assert result.is_error
    assert result.structured_content["code"] == "INTERNAL_ERROR"
