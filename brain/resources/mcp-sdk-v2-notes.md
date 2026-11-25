---
title: MCP Python SDK v2 — notes from Spike S2
type: resource-note
author: Thapan
status: reviewed
created: 2026-11-25
source: https://py.sdk.modelcontextprotocol.io/
requirements: [IF-UI-1, IF-SW-2, IF-SW-5, IF-UI-5, IF-UI-6, IF-UI-8, IF-COM-1, SK-6.4, TBD-9, TBD-11, TBD-14]
---

# MCP Python SDK v2 — notes from Spike S2

**Version:** `mcp` 2.3.0 is the latest stable release (2.0.0 went stable with the 2026-07-28 spec). Pin it exactly. `FastMCP` is now `MCPServer` (`from mcp.server import MCPServer`). Everything below was **run** unless marked *[docs only]* or *[unverified]*.

**One-line summary:** the SDK does what we need, with one gotcha for each of IF-UI-1, IF-SW-5 and IF-UI-5. Return a `CallToolResult` ourselves for every result and error, and do the confirmation step by hand.

## 1. Server, one tool, stdio, Claude Desktop

- `mcp = MCPServer("ytintel")`, register with `@mcp.tool()`, start with `mcp.run()`. With no arguments, `run()` uses **stdio** and blocks.
- One server handles **both protocol eras**. It answers `server/discover` (2026-07-28) and the legacy `initialize` (2025-11-25). Verified: the same tools behave the same in `Client(mode="auto")` → 2026-07-28 and `mode="legacy"` → 2025-11-25, and through a raw `initialize` over a real stdio subprocess.
- Claude Desktop: `uv run mcp install <file>` writes the `claude_desktop_config.json` entry, with an absolute `uv` path, `--frozen` and an exact `mcp` pin. You must **fully quit** Claude Desktop before it reloads the config. Server stderr goes to `mcp-server-<NAME>.log` (macOS `~/Library/Logs/Claude`, Windows `%APPDATA%\Claude\logs`). *[docs only]*
- `mcp run file.py` imports the file and calls `run()` itself, so the `if __name__ == "__main__"` block never runs under it.
- **Still to verify by hand:** that it shows up in Claude Desktop (the "done when" for Task #6), and which protocol era Claude Desktop negotiates.

## 2. Structured content + text block (IF-UI-1)

- Returning a Pydantic model gives you **both** channels automatically, but the text block is **only the JSON** of the model. IF-UI-1 needs summary + JSON, so this isn't enough on its own.
- **Use this:** return `CallToolResult(content=[TextContent(type="text", text=summary + "\n" + json)], structured_content=data)`. The SDK passes it through unchanged (verified).
- Annotate the return as `Annotated[CallToolResult, OutputModel]`. Then (verified):
  - `tools/list` publishes `OutputModel`'s JSON schema as `output_schema` (IF-SW-2 schema export can read it).
  - `structured_content` is **validated** against the schema. A mismatch turns into `is_error=True` with "Error executing tool X".
  - A plain `-> CallToolResult` annotation publishes **no** schema.
- Scalars, lists and unions are wrapped as `{"result": ...}`. Objects aren't. `structured_output=False` makes a tool text-only.

## 3. Tool errors without crashing (IF-SW-5, IF-UI-6)

| What the tool does | What the client gets |
|---|---|
| `raise ToolError("msg")` (`mcp.server.mcpserver.exceptions`) | `is_error=True`, text **prefixed** `Error executing tool <name>: msg`, `structured_content=None` |
| `return CallToolResult(is_error=True, content=[...], structured_content={code, message, next_step})` | Exactly that, structured content kept. **Skips output-schema validation** (verified), so it works on tools with a declared output model |
| any other exception | `is_error=True`, generic `Error executing tool <name>` (no message leaks), traceback logged to stderr |
| `raise MCPError(...)` (`from mcp import MCPError`) | JSON-RPC protocol error. The model sees **no** result. Don't use it for tool failures |

→ **Decision for #61:** one boundary helper builds an error `CallToolResult` with `{code, message, next_step}` in both `structured_content` and the text. `ToolError` can't carry structured data, and its prefix would break our message wording. A catch-all at the same boundary maps anything unexpected to `INTERNAL_ERROR` (QA-USE-1 AC-2).

## 4. Elicitation in v2 (IF-UI-5, TBD-9, TBD-11)

- **Where to read client support:** `ctx.client_capabilities.elicitation` (an `ElicitationCapability` with `form` / `url`, or `None`). The protocol version is in `ctx.protocol_version`. `Context` is from `mcp.server.mcpserver`; declare it as a tool parameter typed `Context`. In 2026-07-28 the client sends its capabilities in each request's `_meta`. The SDK hides that, and the same property works in both eras (verified).
- **How the 2026-07-28 wire flow works:** the server **returns** `InputRequiredResult(input_requests={key: ElicitRequest}, request_state=...)`. The client asks the user and **re-sends the whole `tools/call`** with `input_responses` plus the echoed `request_state`. This matches TBD-11. The legacy push call `ctx.elicit()` fails on 2026 connections.
- The SDK seals `request_state` with a per-process key by default, with a 600 s TTL per round. That's fine for one stdio process.

Three ways to ask, all tested in both eras:

| Pattern | No capability | Accept | Decline |
|---|---|---|---|
| A. `Annotated[ElicitationResult[M], Resolve(fn)]` | **`MCPError`** (protocol error; the tool never runs) | ✓ | ✓ shows `DeclinedElicitation` |
| A′. Resolver checks caps; annotation `ElicitationResult[M] \| None` (or a union) | ✓ returns `None` | gives a bare `M` (unwrapped) | ✗ `is_error`, SDK wording "could not resolve: elicitation was decline" |
| **B. By hand in the body**: check caps → legacy: `await ctx.elicit()` / 2026: return `InputRequiredResult`, read `ctx.input_responses` on retry | ✓ our fallback | ✓ | ✓ we control the wording |

→ **Pattern B** is the only one that handles all three outcomes in our own words. Details are in the ADR-0005 notes.
- **Gotcha (2026 era):** on retry the **tool body runs again from the top**. Everything before the elicitation step (create_playlist steps 1–2) must be read-only. That already holds: the token is consumed only at step 7.
- Elicitation schemas must be flat (`str`/`int`/`float`/`bool`/`Literal`). For yes/no use `{ok: bool}`.
- **Client support (Nov 2026):** Claude Code supports elicitation. Claude Desktop chat didn't as of April 2026. There are open bug reports that Desktop's Cowork runtime *declares* the capability but auto-cancels or never renders the prompt. TBD-9 option (b) still stands. Also treat `cancel` as "not confirmed".

## 5. Read-only resources for `skill://` (SK-6.4, TBD-14)

- `mcp.add_resource(TextResource(uri="skill://local-check/SKILL.md", name="local-check", mime_type="text/markdown", text=...))` (`mcp.server.mcpserver.resources`). Verified: it appears in `resources/list` with `text/markdown` and reads back.
- Or use the decorator `@mcp.resource("skill://x/SKILL.md", mime_type="text/markdown")`. A URI with no `{placeholder}` is a static resource.
- MCP has no resource write method, so resources are read-only by protocol.
- Option for ADR-0010: the SDK ships a `Skills` extension (`mcp.server.skills.Skills`, SEP-2640) that adds `list_skills` / `get_skill` discovery on top of the same `skill://` resources. You still have to load the file contents yourself. Plain `TextResource`s already satisfy SK-6.4. *[docs only]*

## 6. Tool annotations

- Supported: `@mcp.tool(annotations=ToolAnnotations(read_only_hint=..., destructive_hint=..., idempotent_hint=..., open_world_hint=...))`, with `ToolAnnotations` from `mcp.types`. Field names are snake_case. They appear in `tools/list` (verified).
- They're **hints only**. Clients may ignore them, so they're no substitute for the server-side gate (BR-3). The spec defines `destructive_hint` / `idempotent_hint` only for non-read-only tools.

## 7. Anything on stdout besides JSON-RPC? (IF-COM-1)

Verified over a real stdio subprocess:
- The SDK itself wrote **nothing** but JSON-RPC to stdout.
- `print()` **inside a tool** → diverted to stderr. While serving, the transport moves the wire to private file descriptors.
- `print()` **at import time** (before `run()`) → **landed on stdout and corrupts the stream.** Any import-time output from a dependency would do the same. The S1 OAuth spike should check `run_local_server`.
- `MCPServer(...)` calls `logging.basicConfig()` on the **root logger** to stderr (`log_level=`, default INFO). Use `logging.getLogger(__name__)`. `ctx.info()` etc. are deprecated (protocol logging was removed in 2026-07-28).
- Test idea for #17: start the server as a subprocess, send `initialize` + `tools/list`, and assert every stdout line passes `json.loads` (this spike's harness does exactly that).

## Sources

- https://py.sdk.modelcontextprotocol.io/ (v2 docs: tools, structured-output, handling-errors, elicitation, multi-round-trip, resources, skills, run, real-host, logging, migration)
- https://github.com/modelcontextprotocol/python-sdk (src/mcp/server/mcpserver/context.py, tools/base.py)
- https://modelcontextprotocol.io/specification/2026-07-28/changelog
- Local spike runs against mcp==2.3.0, Python 3.13 (in-memory Client in both protocol eras + raw stdio subprocess)

## Links

- Related: [[mcp-architecture-overview]], [[prompt-injection-and-confirmation]], [[adr-0005-notes]], [[agent-skills-format]]
- Issues/PRs: Task #6 (Spike S2), #60 result envelope, #61 error results, #62 registration, #69 skills as resources, #17 walking skeleton; ADR-0005, ADR-0010
