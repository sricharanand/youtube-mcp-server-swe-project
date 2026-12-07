---
title: "Stage 2 review: design"
type: project-note
author: Thrissha Arcot
status: reviewed
created: 2026-12-07
source: team
requirements: [KB-5, SE-2, SE-3]
---

# Stage 2 review: design

Covers the design stage, released as 0.1.0 on 2026-11-28, and the design documents finished after it. Written on 2026-12-07 from the pull requests, the reviews and our session notes.

## What we delivered
- The design document, `docs/architecture.md`, with UML, C4 and ER diagrams.
- 12 ADRs, each citing at least one note in this vault.
- The `brain-refine`, `brain-query` and `local-check` skills.
- The domain models and ports that the rest of the code was built on (#105).

## What worked
- **Spikes before decisions.** Trying sign-in over stdio showed that Google's library prints to stdout, which would have broken the MCP connection ([[oauth-on-stdio-spike]]). Trying the SDK showed that its own argument check skips our error format ([[mcp-sdk-argument-validation]]). Both changed the design before any feature code existed.
- **Reviewing the contract before freezing it.** The review of #105 found that a quota reservation could never be released. Fixing that in an interface was cheap. Fixing it after three people had built on it would not have been.
- **Writing ADRs from notes.** The notes for ADR-0004 and ADR-0005 ([[adr-0004-notes]], [[adr-0005-notes]]) were already in the vault, so the ADRs mostly recorded reasons we had agreed on.

## What did not work
- **Diagrams fell behind the code.** The class diagram in #108 showed the contract from before the #105 review and had to be redone.
- **Some decisions were not written down.** The 451-unit cost of an 8-video playlist was agreed in conversation, so the vault still had the old figure ([[youtube-quota-costs]]).
- **Stacked pull requests.** Squash-merging the first one left the others with conflicts.
- **Late paperwork.** Several ADRs were merged after the stage date and kept the status "Proposed". This review note was also late.

## What to change
- Draw a diagram after the code it describes is merged, or update it in the same pull request.
- Put every team decision in the vault on the day it is made.
- Keep pull requests independent and small. Avoid stacks.
- Write the review note in the same week as the stage.

## Links
- Related notes: [[second-brain-pattern]], [[ai-session-repo-skeleton-and-ci]], [[ai-session-mcp-layer-d0-d3]], [[stage-3-review]]
- Issues / PRs: #92, #96, #104, #105, #106, #108, #135, #139, #145, #151, #163
