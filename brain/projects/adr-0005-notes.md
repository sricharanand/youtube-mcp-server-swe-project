---
title: "Notes for ADR-0005: elicitation when available, token + chat turn otherwise"
type: project-note
author: Thapan
status: reviewed
created: 2026-11-26
source: team
requirements: [IF-UI-5, FR-5.3, SEC-4, BR-3, TBD-9, TBD-11]
---

# Notes for ADR-0005: elicitation when available, token + chat turn otherwise

Input for the full ADR (D6). Evidence: [[mcp-sdk-v2-notes]] §4 (run against mcp==2.3.0), [[prompt-injection-and-confirmation]].
Records: TBD-9 option (b), TBD-11 (2026-07-28 uses `input_required`). Requirements: IF-UI-5, FR-5.3, SEC-4, BR-3.

## Context the ADR must state

- The 2026-07-28 spec removed server→client requests. Elicitation is now **returned** as `InputRequiredResult`, and the client re-sends the whole `tools/call` with `input_responses` and the echoed `request_state`. Legacy (2025-11-25) clients still use the push model (`ctx.elicit`). Our server must handle both, because the SDK serves both eras from one process.
- Support is read per request from `ctx.client_capabilities.elicitation` (`None` = not supported). The protocol era comes from `ctx.protocol_version`.
- Client reality (Nov 2026): Claude Code supports elicitation. Claude Desktop chat doesn't. Desktop's Cowork runtime has open reports of *declaring* elicitation and then auto-cancelling or hanging. So "declared" ≠ "the user saw it".

## Options considered

1. **SDK resolver** `Annotated[ElicitationResult[Confirm], Resolve(fn)]`. Least code, but if the client lacks the capability the SDK raises a protocol-level `MCPError` before our code runs, so there's no token fallback. Making the annotation optional (`| None`) to allow a fallback makes decline come back as an SDK error with SDK wording (verified). **Rejected.**
2. **Hand-rolled in step 3 of `create_playlist`** (verified in both eras): no capability → token-only path; legacy era → `await ctx.elicit(...)`; 2026 era → return `InputRequiredResult` on the first pass and read `ctx.input_responses["confirm"]` on the retry. **Recommended.** We control every outcome and its wording.
3. Refuse to create when there's no elicitation (TBD-9 option a). **Rejected:** Claude Desktop chat would then be unable to create. Claude Code could, since it supports elicitation.

## Shape of option 2 (skeleton only)

Superseded by [ADR-0005](../../docs/adr/0005-elicitation-when-available.md): it asks only
clients with form elicitation (URL-only clients take the token path), and refuses a
2026-era retry that carries our `request_state` but no answer. The sketch below is the
first draft and does neither.

```python
def _confirm_with_user_if_possible(preview, ctx) -> CallToolResult | InputRequiredResult | None:
    caps = ctx.client_capabilities
    if caps is None or caps.elicitation is None:
        return None                      # token + SK-2.2 chat turn (TBD-9 b)
    if _is_legacy(ctx.protocol_version):
        # await ctx.elicit(msg, Confirm) -> accept+ok → None; else → declined result
        ...
    answer = (ctx.input_responses or {}).get("confirm")
    if answer is None:
        # return InputRequiredResult(input_requests={"confirm": ElicitRequest(...)})
        ...
    # answer.action == "accept" and answer.content["ok"] is True → None; else → declined result
```

## Consequences / rules to write into the ADR

- **Only `accept` with `ok == true` proceeds.** `decline`, `cancel`, missing or malformed content → result says nothing was created, 0 writes (IF-UI-5 AC-2). Treat `cancel` the same as `decline`, given the Cowork auto-cancel reports.
- **On retry the body runs again from step 1** (2026 era). Steps 1–2 must stay read-only and the token must not be consumed before step 7. The current design already does this; add a test that the token stays `Issued` after the first (input_required) pass.
- The prompt message shows count, total duration and title only (IF-UI-5). The title can be user/topic text: keep it short and never include YouTube text (SEC-5).
- `request_state` is sealed by the SDK (per-process key, 600 s TTL per round). That's enough for stdio. In the end ADR-0005 puts the preview's token hash in it, so an answer counts only for the preview it was asked about.
- Elicitation is a second factor on top of the token, not a replacement: the token check (step 2) runs in every path.
- Tests: no-cap → token path; legacy accept / decline / cancel; 2026 first pass returns input_required with 0 writes; 2026 retry accept / decline; malformed response → no write. Use `Client(server, mode="legacy" | "auto", elicitation_callback=...)`.
- Demo: show elicitation in **Claude Code**, and the token + chat turn in Claude Desktop (R3 mitigation).

## Open questions

- Which era does Claude Desktop negotiate over stdio? (Check `ctx.protocol_version` in a log line during the Desktop test.)
- Does `_is_legacy` compare version strings or use an SDK constant? Look for a constant before comparing dates as strings.
