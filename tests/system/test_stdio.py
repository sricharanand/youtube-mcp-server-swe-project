"""Walking skeleton over real stdio (#40, plan task #17).

Starts `python -m ytintel` as a subprocess, talks to it with the SDK's own MCP client, and
checks every byte the server wrote to stdout: only JSON-RPC messages, one per line
(IF-COM-1). Logs belong on stderr.
"""

import json
import sys
from pathlib import Path

import anyio
import pytest
from mcp import Client, StdioServerParameters

REPO = Path(__file__).resolve().parents[2]
RECORDER = Path(__file__).with_name("stdout_recorder.py")


async def _session(record: Path) -> tuple[str, object]:
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(RECORDER), str(record), sys.executable, "-m", "ytintel"],
        cwd=str(REPO),
    )
    with anyio.fail_after(60):
        async with Client(params) as client:
            version = client.protocol_version
            tools = await client.list_tools()
            result = await client.call_tool("get_quota_status", {})
    return version, (tools, result)


@pytest.fixture(scope="module")
def session(tmp_path_factory: pytest.TempPathFactory):
    record = tmp_path_factory.mktemp("stdio") / "stdout.bin"
    version, (tools, result) = anyio.run(_session, record)
    return version, tools, result, record.read_bytes()


@pytest.mark.req("IF-COM-1")
def test_python_dash_m_starts_the_server_and_completes_the_handshake(session):
    version, _, _, _ = session
    assert version


@pytest.mark.req("IF-COM-1")
def test_every_stdout_line_is_a_json_rpc_message(session):
    *_, stdout = session
    lines = stdout.decode("utf-8").split("\n")
    assert lines[-1] == "", "stdout must end with a newline after the last message"
    messages = lines[:-1]
    assert len(messages) >= 3  # at least: handshake, tools/list and tools/call replies
    for number, line in enumerate(messages, start=1):
        message = json.loads(line)  # raises on anything that isn't JSON
        assert isinstance(message, dict), f"line {number} is not a JSON object"
        assert message.get("jsonrpc") == "2.0", f"line {number} is not JSON-RPC 2.0"
        assert "result" in message or "error" in message or "method" in message


@pytest.mark.req("IF-COM-1", "AUTH-6")
def test_get_quota_status_answers_over_stdio(session):
    _, tools, result, _ = session
    assert "get_quota_status" in [tool.name for tool in tools.tools]
    assert not result.is_error
    assert {"searches_used", "units_used", "units_remaining", "resets_at"} <= set(
        result.structured_content
    )
