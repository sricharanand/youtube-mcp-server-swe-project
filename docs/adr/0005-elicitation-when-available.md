# ADR-0005: Elicitation when the client supports it, token + chat turn otherwise

- Status: Accepted
- Date: 2026-12-03
- Deciders: Thapan K, to be reviewed by Thrissha Arcot and Sricharan Anand
- Requirements: IF-UI-5, FR-5.3, SEC-4, BR-3, TBD-9, TBD-11
- Sources: [[mcp-sdk-v2-notes]], [[prompt-injection-and-confirmation]], [[adr-0005-notes]]

## Context
The confirmation token (ADR-0004) proves *what* `create_playlist` will create. It does not
prove the *user* agreed: a misled model could call the tool on its own with a valid token.
MCP elicitation lets the server ask the user directly, outside the model's control (IF-UI-5).

Three facts shape the decision ([[mcp-sdk-v2-notes]] §4):
- The 2026-07-28 protocol returns elicitation as an `InputRequiredResult` and the client
  re-sends the whole `tools/call`; legacy clients still use the push model. One server
  process serves both.
- Support is read per request from `ctx.client_capabilities.elicitation`; `None` means
  not supported.
- Claude Code supports elicitation. Claude Desktop chat does not, and Cowork has open
  reports of declaring it and then auto-cancelling. "Declared" is not "the user saw it".

## Decision
Step 3 of `create_playlist` is written by hand (TBD-9 option b):
1. **No elicitation capability:** skip the prompt. The token check (step 2) plus the
   skill's confirmation turn (SK-2.2) carry the confirmation.
2. **Legacy era:** `await ctx.elicit(...)` with a flat `{ok: bool}` schema.
3. **2026 era:** return `InputRequiredResult` on the first pass; read
   `ctx.input_responses["confirm"]` on the retry.
4. **Only `accept` with `ok == true` proceeds.** Decline, cancel, missing or malformed
   content all answer "nothing was created" with 0 writes (IF-UI-5 AC-2).
5. **The prompt shows count, total duration and title only.** The title is client text,
   so it is kept short and never includes YouTube text (SEC-5).
6. **Elicitation adds to the token, never replaces it.** Step 2 runs on every path.
7. **The token stays `issued` through the prompt.** On a 2026-era retry the body runs from
   the top, so steps 1 to 2 are read-only and the token is consumed only at step 7.

## Consequences
- Good: where a client can ask, the user's own click is the confirmation; where it cannot,
  both demo clients can still create playlists.
- Good: we control the wording of every outcome, including decline.
- Cost: two code paths (legacy and 2026) to test: no capability, legacy accept, decline
  and cancel, 2026 first pass and retry, malformed response.
- Implemented in `server/confirmation.py`. The 2026-era question carries the preview's
  token hash as sealed `request_state`, so an answer only counts for the preview it was
  asked about. The question does not yet show the total duration, because the stored
  preview has no durations.
- Demo: show elicitation in Claude Code, and token + chat turn in Claude Desktop.

## Alternatives considered
- **SDK resolver (`Resolve`).** Rejected: a client without the capability gets a
  protocol-level error before our code runs, so there is no token fallback, and a decline
  comes back in SDK wording.
- **Refuse to create without elicitation (TBD-9 option a).** Rejected: neither demo
  client could then create a playlist.
