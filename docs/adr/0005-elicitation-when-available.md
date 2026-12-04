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
  not supported. The capability has separate `form` and `url` members; an empty one
  means form.
- Claude Code supports elicitation. Claude Desktop chat does not, and Cowork has open
  reports of declaring it and then auto-cancelling. "Declared" is not "the user saw it".

## Decision
Step 3 of `create_playlist` is written by hand (TBD-9 option b). It is implemented by
PR #165 (`server/confirmation.py`). Until that merges, every client takes the token-only
path of point 1.
1. **No form elicitation:** skip the prompt. The token check (step 2) plus the skill's
   confirmation turn (SK-2.2) carry the confirmation. This covers a missing capability and
   a client that declares only URL-mode elicitation, which cannot answer a form question.
   A bare `elicitation: {}` counts as form support, as the spec says.
2. **Legacy era:** `ctx.elicit(...)` with a flat `{ok: bool}` schema.
3. **2026 era:** return `InputRequiredResult` on the first pass; read
   `ctx.input_responses["confirm"]` on the retry. The question carries the preview's token
   hash as the SDK-sealed `request_state`, so an answer counts only for the preview it was
   asked about. A retry with our state but no answer is refused, not asked again.
4. **Only `accept` with `ok` exactly `true` proceeds.** `ok` is validated strictly, so
   `"yes"`, `"true"` or `1` do not count on either era. Decline, cancel, missing or
   malformed content, or an error from the client while asking, all answer
   `CONFIRMATION_INVALID` with 0 writes (IF-UI-5 AC-2), never `INTERNAL_ERROR`.
5. **The prompt shows count, total duration and title.** The preview store keeps the
   total duration with the preview for this (`PendingPreview.total_seconds`, database
   migration 2). The server adds no YouTube text of its own (SEC-5). The title is the
   client's `title` argument (up to 150 characters) or the preview topic, so it is
   untrusted: a model could copy a video title into it. It is shown on one line, with its
   quotes made plain and shortened to 80 characters, so it cannot reshape the question.
6. **Elicitation adds to the token, never replaces it.** Step 2 runs on every path.
7. **The token stays `issued` through the prompt.** On a 2026-era retry the body runs from
   the top, so steps 1 to 2 are read-only and the token is consumed only at step 7.

## Consequences
- Good: where a client can ask, the user's own click is the confirmation; where it cannot,
  as in Claude Desktop chat, it can still create playlists.
- Good: we control the wording of every outcome, including decline.
- Cost: two code paths (legacy and 2026) to test: no capability, URL-only, legacy accept,
  decline and cancel, 2026 first pass and retry, malformed and non-boolean answers.
- Cost: a client that declares form elicitation and then closes the question on its own,
  as reported for Cowork, can never create a playlist through it: every attempt is a
  cancel, so `CONFIRMATION_INVALID`. We accept this, because treating a cancel as consent
  would defeat the step. The workaround is to use another client; confirming in the chat
  does not help, because that client is asked again. #165 adds this advice to
  `docs/troubleshooting.md` and the skill's error table.
- Cost: a client that declares only URL-mode elicitation is never asked, so it relies on
  the token and the chat turn alone, like a client without elicitation.
- The asking round of a 2026-era call is logged with outcome `input_required`, not `ok`.
- The SDK seals `request_state` with a per-process key. Its lifetime is set to 1 hour,
  longer than the 10-minute token, so a late answer reaches the token check and gets
  `CONFIRMATION_INVALID`. An answer sent across a server restart is refused by the SDK
  with a protocol error, and nothing is written.
- Demo: show elicitation in Claude Code, and token + chat turn in Claude Desktop.

## Alternatives considered
- **SDK resolver (`Resolve`).** Rejected: a client without the capability gets a
  protocol-level error before our code runs, so there is no token fallback, and a decline
  comes back in SDK wording.
- **Refuse to create without elicitation (TBD-9 option a).** Rejected: Claude Desktop chat
  could then never create a playlist. Claude Code could, since it supports elicitation.
