"""MCP server entry point (Spike S2 draft — skeleton, bodies are TODO).

Verified against mcp==2.3.0. See [[mcp-sdk-v2-notes]].
IF-COM-1: nothing in this module (or anything it imports) may print at import time.
"""

import logging
from typing import Annotated

from pydantic import BaseModel

from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.types import CallToolResult, TextContent, ToolAnnotations

log = logging.getLogger(__name__)  # MCPServer points the root logger at stderr

mcp = MCPServer("ytintel", instructions="TODO: one sentence on when to use these tools.")


class QuotaStatus(BaseModel):
    """Output model: becomes the tool's published output_schema (IF-SW-2)."""

    searches_used: int
    units_used: int
    units_remaining: int
    resets_at: str


def ok_result(summary: str, data: BaseModel) -> CallToolResult:
    """IF-UI-1: text = summary + newline + JSON; structured_content = same data.

    """
    text = f"{summary}\n{data.model_dump_json()}"
    return CallToolResult(
        content=[TextContent(type="text", text=text)],
        structured_content=data.model_dump(),
    )


def error_result(code: str, **params: object) -> CallToolResult:
    """IF-SW-5 / IF-UI-6: is_error=True, {code, message, next_step} in both channels.

    TODO (#61): look up message + next_step for `code`; don't use ToolError (adds a prefix, no structured data).
    """
    raise NotImplementedError


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False))
def get_quota_status(ctx: Context) -> Annotated[CallToolResult, QuotaStatus]:
    """Report today's YouTube quota use and when it resets. Costs no quota."""
    log.info("Client protocol version: %s", ctx.protocol_version)  # stderr only (IF-COM-1)
    # TODO (#17): ask the quota service instead of placeholders.
    status = QuotaStatus(
        searches_used=0,
        units_used=0,
        units_remaining=10_000,
        resets_at="2026-11-26T08:00:00Z",
    )
    return ok_result("Placeholder quota status (spike, not real data).", status)


def register_skill_resources(server: MCPServer) -> None:
    """SK-6.4: expose skills/<name>/SKILL.md as read-only skill://<name>/SKILL.md.

    TODO (#69): for each skill folder, server.add_resource(TextResource(uri=..., name=...,
    mime_type="text/markdown", text=...)). Read files at startup (SK-6.4 AC-2).
    """


def main() -> None:
    register_skill_resources(mcp)
    mcp.run()  # no argument = stdio


if __name__ == "__main__":
    main()