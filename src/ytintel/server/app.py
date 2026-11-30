"""MCP server entry point.

Verified against mcp==2.3.0. See [[mcp-sdk-v2-notes]].
IF-COM-1: nothing in this module (or anything it imports) may print at import time.
The tools are in server/tools.py, the skill resources in server/skills.py.
"""

import logging

from mcp.server import MCPServer

from ytintel.observability.logging import configure_logging
from ytintel.server.skills import load_skill_resources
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
    resources=load_skill_resources(),  # SK-6.4: read once, at startup
    middleware=[validate_tool_call],
)


def main() -> None:
    # After MCPServer() exists, because it installs its own root handler. Ours writes
    # redacted JSON to stderr, so registered secrets (issued tokens) never reach a log.
    configure_logging()
    mcp.run()  # no argument = stdio


if __name__ == "__main__":
    main()
