"""MCP server entry point.

Verified against mcp==2.3.0. See [[mcp-sdk-v2-notes]].
IF-COM-1: nothing in this module (or anything it imports) may print at import time.
The tools themselves are in server/tools.py.
"""

import logging

from mcp.server import MCPServer

from ytintel.server.tools import build_tools, validate_tool_call

log = logging.getLogger(__name__)  # MCPServer points the root logger at stderr

INSTRUCTIONS = (
    "Use these tools to research YouTube videos and channels by objective metadata, to"
    " analyse the signed-in user's own activity, and to build a time-boxed playlist that is"
    " created only after the user confirms its preview."
)

mcp = MCPServer(
    "ytintel",
    instructions=INSTRUCTIONS,
    tools=build_tools(),
    middleware=[validate_tool_call],
)


def register_skill_resources(server: MCPServer) -> None:
    """SK-6.4: expose skills/<name>/SKILL.md as read-only skill://<name>/SKILL.md.

    TODO (#76): for each skill folder, server.add_resource(TextResource(uri=..., name=...,
    mime_type="text/markdown", text=...)). Read files at startup (SK-6.4 AC-2).
    """


def main() -> None:
    register_skill_resources(mcp)
    mcp.run()  # no argument = stdio


if __name__ == "__main__":
    main()
