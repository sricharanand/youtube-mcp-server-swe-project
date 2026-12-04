---
title: "Notes for ADR-0004: confirmation token, hashed, single-use, short-lived"
type: project-note
author: Thrissha Arcot
status: reviewed
created: 2026-11-29
source: team
requirements: [SEC-4, DATA-4, BR-4, SAFE-2, IF-UI-5]
---

# Notes for ADR-0004: confirmation token, hashed, single-use, short-lived

Draft input for ADR-0004, written from the vault during a brain-query eval run (BQ-3).
ADR-0004 itself is Thapan's to write.

## What the notes say

- A playlist must never be created because a video's description asked for it. Text that
  arrives from YouTube is data, and only the user can authorise a write
  ([[prompt-injection-and-confirmation]]).
- The gate therefore cannot live in the model's reasoning. It has to be something the
  server checks: a value the server issued, that the user's own turn carried back.
- An MCP client may or may not support elicitation, so the design needs an answer for
  both cases ([[adr-0005-notes]]).

## Draft decision

1. `preview_playlist` issues a random token and stores only its SHA-256 hash, never the
   token itself (DATA-4).
2. Besides the token, `create_playlist` accepts only an optional title, checked by
   the input model. No video IDs and no other fields, so a hijacked call cannot
   choose the content.
3. A token is valid once, for 10 minutes, and only in the `issued` state. Issuing a new
   preview marks every other issued preview `replaced` in the same transaction (BR-4).
4. Consuming is one atomic update, so two calls arriving together create one playlist
   (DATA-4 AC-2).
5. The playlist is always created private; the request has no visibility field
   (SAFE-2).

## Open

- Whether elicitation replaces the token when the client supports it, or runs alongside
  it, is ADR-0005's question, not this one ([[adr-0005-notes]]).

## Links

- Related notes: [[prompt-injection-and-confirmation]], [[adr-0005-notes]]
- Issues / PRs: #38, #74, #75
