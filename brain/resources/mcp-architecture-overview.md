---
title: MCP Architecture Overview (spec 2026-07-28)
type: inbox-note
author: Thapan
status: proposed
created: 2026-11-08
source: https://modelcontextprotocol.io/docs/2026-07-28/learn/architecture
requirements: []
---

# MCP Architecture Overview (spec 2026-07-28)

## Summary
MCP connects an AI application (the host) to context providers (servers). The host creates one client per server, and each client keeps a dedicated connection. Messages are JSON-RPC 2.0 over either stdio (local) or Streamable HTTP (remote). In version 2026-07-28 the protocol is stateless: every request carries the protocol version and client capabilities in `_meta`, and servers must answer `server/discover` to report versions, capabilities and identity. Servers expose tools, resources and prompts; clients can offer elicitation. Sampling and logging are deprecated. Change notifications are opt-in through `subscriptions/listen`.

## Key points
- Participants: host (e.g. Claude Code) → one client per server → server. Stdio servers are usually single-client; HTTP servers serve many.
- Two layers: data layer (JSON-RPC semantics, primitives) and transport layer (connection, framing, auth).
- Stateless: each request has `io.modelcontextprotocol/protocolVersion` and `clientCapabilities` in `_meta`; `clientInfo` should be included. Unsupported version gives `UnsupportedProtocolVersionError` listing supported versions.
- `server/discover` is mandatory for servers to implement but optional for clients to call. Responses carry `ttlMs` and `cacheScope` for caching.
- Server primitives: tools (`tools/list`, `tools/call`), resources, prompts. Tools have `name`, `title`, `description`, `inputSchema` (JSON Schema). Results have `resultType: "complete"` and a `content` array.
- Client primitive: elicitation (`elicitation/create`, via the Multi Round-Trip Requests pattern). Deprecated: sampling, logging (use stderr or OpenTelemetry).
- Notifications are opt-in and best effort: client opens `subscriptions/listen` with a filter (e.g. `toolsListChanged`), server acknowledges, then sends `notifications/tools/list_changed` tagged with the subscription ID. Clients should still poll.
- Streamable HTTP supports bearer tokens, API keys and custom headers; OAuth is recommended.
- Optional extensions exist, e.g. Tasks for long-running requests.

## How this applies to our project
- Our YouTube server is a remote or local MCP server, so it must implement `server/discover` and handle `_meta` version and capability fields on every request, with no reliance on session state.
- Tool definitions need unique, descriptive names (e.g. `youtube_search_videos`) and a full `inputSchema`.
- Confirmation before creating playlists maps onto elicitation, which the client must declare as a capability. Check the client's declared capabilities before relying on it.
- Do not build on sampling or protocol logging; log to stderr.
- OAuth for the YouTube API is separate from MCP transport auth; keep both in mind for the Streamable HTTP option.
- Requirement IDs not yet assigned (see open question in the log/PR).

## Links
- Related notes: [[srs-conventions]]
- Issues / PRs: #
