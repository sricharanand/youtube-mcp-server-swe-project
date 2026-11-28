---
title: MCP Python SDK v2 — argument validation, middleware and stdout
type: resource-note
author: Thapan
status: reviewed
created: 2026-11-28
source: https://pypi.org/project/mcp/2.3.0/
requirements: [SEC-2, IF-SW-2, IF-UI-6, IF-COM-1]
---

# MCP Python SDK v2 — argument validation, middleware and stdout

## Summary
With `mcp` 2.3.0, `MCPServer` checks tool arguments against the tool's signature before our code runs. Bad arguments get the SDK's own error text, not our `INVALID_INPUT`, and that text repeats the rejected value. Unknown arguments are accepted silently. A server middleware sees the raw arguments first and can answer with our own error result, so that is where our input models must run. Separately, the SDK's stdio client keeps working when a server writes stray text to stdout, so only recording raw stdout proves IF-COM-1. Everything below was run unless marked *[docs only]*.

## Key points
- **Signature limits are enforced by the SDK.** A tool declared with `limit: Annotated[int, Field(ge=1, le=50)]` publishes `"minimum": 1, "maximum": 50` in its input schema, and a call with `limit: 51` never reaches the tool body.
- **The SDK's rejection breaks our error rules.** The result is `is_error=True`, with no structured content, and text that starts `Error executing tool flat: 1 validation error for flatArguments` and includes `input_value=51`. There is no code and no next step (IF-UI-6), and the caller's value is echoed. The server logs only the field names (`Tool 'flat' rejected arguments: ['limit']`).
- **Unknown arguments pass.** `{"limit": 5, "extra": 1}` succeeds, and `extra` is dropped without a word. Nested Pydantic models behave the same as flat parameters.
- **Middleware runs before validation.** `MCPServer(..., middleware=[fn])` takes `async def fn(ctx, call_next)`. For a tool call, `ctx.method == "tools/call"` and `ctx.params` is a plain dict: `{"name": ..., "arguments": {...}, "_meta": {...}}`. Returning a `CallToolResult` without calling `call_next` answers the call. Verified: `limit: 51` came back as our own `INVALID_INPUT` result with structured details, and the tool body ran only for the valid call.
- **The middleware API may change.** The SDK's own docstring warns that it may change in a 2.x minor release. Pin `mcp` exactly and keep a test that goes through the real MCP client. *[docs only]*
- **The stdio client tolerates stray stdout.** A server that printed `starting...` before the first message still completed the handshake and a tool call through `Client(StdioServerParameters(...))`. The client only logged a JSON parse error. So a passing client session doesn't prove that stdout is clean.

## How this applies to our project
- `server/inputs.py` (#111) is the single source of truth for arguments. `parse_arguments()` turns any invalid input into `INVALID_INPUT` with `field`, `limit` and `accepted` details, and never repeats the value.
- Tool registration (plan task #62, issue #69) adds one middleware that runs `parse_arguments()` on every `tools/call` and returns `error_result(...)` from `server/errors.py` when it fails. The published input schemas still come from the same models (IF-SW-2), so the SDK's own check becomes a second line that should never fire.
- Issue #69 needs a test through the MCP client: `limit: 51` gives our `INVALID_INPUT`, with 0 API calls.
- The walking-skeleton test (#114) runs the real server behind a relay that records every stdout byte, and checks each line is a JSON-RPC 2.0 message (IF-COM-1). It doesn't trust the client to notice.

## Links
- Related notes: [[mcp-sdk-v2-notes]], [[mcp-architecture-overview]], [[prompt-injection-and-confirmation]]
- Issues / PRs: #69, #111, #114
