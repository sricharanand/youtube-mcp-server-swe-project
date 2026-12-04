"""Error catalogue and error results (QA-USE-1, IF-UI-6, SEC-6)."""

import json

import anyio
import pytest
from mcp import Client
from mcp.server import MCPServer

from ytintel.domain.errors import ErrorCode, YtIntelError
from ytintel.server.errors import error_result, tool_boundary
from ytintel.server.messages import MESSAGES

FAKE_SECRET = "ya29.FAKE-access-token-do-not-leak"  # noqa: S105 - deliberate fake for leak tests


@pytest.mark.req("QA-USE-1")
def test_catalogue_has_exactly_the_10_codes():
    assert len(ErrorCode) == 10
    assert set(MESSAGES) == set(ErrorCode)


@pytest.mark.req("QA-USE-1")
@pytest.mark.parametrize("code", list(ErrorCode))
def test_every_code_has_a_message_and_a_next_step(code):
    text = MESSAGES[code]
    assert text.message.strip()
    assert text.next_step.strip()


@pytest.mark.req("IF-UI-6")
@pytest.mark.parametrize("code", list(ErrorCode))
def test_error_result_carries_code_message_and_next_step_in_both_channels(code):
    result = error_result(code)
    assert result.is_error is True
    assert result.structured_content == {
        "code": str(code),
        "message": MESSAGES[code].message,
        "next_step": MESSAGES[code].next_step,
    }
    shown = result.content[0].text
    assert MESSAGES[code].message in shown
    assert MESSAGES[code].next_step in shown


@pytest.mark.req("SEC-6")
def test_details_keep_allowed_values_and_drop_secrets():
    result = error_result(
        ErrorCode.QUOTA_INSUFFICIENT,
        {
            "reset_at": "2026-11-27T08:00:00Z",
            "token": FAKE_SECRET,  # key not allowed
            "field": "user@example.com",  # allowed key, but looks like an email
        },
    )
    assert result.structured_content["details"] == {"reset_at": "2026-11-27T08:00:00Z"}
    dumped = result.content[0].text + json.dumps(result.structured_content)
    assert FAKE_SECRET not in dumped
    assert "user@example.com" not in dumped


@pytest.mark.req("SEC-6", "IF-UI-6")
def test_our_own_handle_wording_is_not_mistaken_for_an_email():
    accepted = "a YouTube channel URL, an @handle or a channel ID"
    result = error_result(ErrorCode.INVALID_INPUT, {"field": "channel", "accepted": accepted})
    assert result.structured_content["details"] == {"field": "channel", "accepted": accepted}


def _call(server: MCPServer, tool: str):
    async def go():
        async with Client(server) as client:
            return await client.call_tool(tool, {})

    return anyio.run(go)


@pytest.mark.req("SEC-6")
@pytest.mark.req("IF-UI-6")
def test_crash_with_secret_in_error_text_does_not_leak():
    server = MCPServer("test")

    @server.tool()
    @tool_boundary
    def crashing_tool() -> str:
        """Always crashes."""
        raise RuntimeError(f"refresh failed for token {FAKE_SECRET}")

    result = _call(server, "crashing_tool")

    assert result.is_error is True
    assert result.structured_content["code"] == "INTERNAL_ERROR"
    answer = result.content[0].text + json.dumps(result.structured_content)
    assert FAKE_SECRET not in answer
    assert "Traceback" not in answer
    assert "RuntimeError" not in answer


@pytest.mark.req("IF-SW-5")
def test_known_error_becomes_its_code_with_details():
    server = MCPServer("test")

    @server.tool()
    @tool_boundary
    async def quota_tool() -> str:
        """Always out of quota."""
        raise YtIntelError(
            ErrorCode.QUOTA_INSUFFICIENT,
            case="estimate_over",
            details={"reset_at": "2026-11-27T08:00:00Z"},
        )

    result = _call(server, "quota_tool")

    assert result.is_error is True
    assert result.structured_content["code"] == "QUOTA_INSUFFICIENT"
    assert result.structured_content["details"] == {"reset_at": "2026-11-27T08:00:00Z"}
    assert "estimate_over" not in result.content[0].text  # case is for logs only
