---
title: SRS Conventions
type: area-note
author: Sricharan Anand
status: proposed
created: 2026-11-08
source: team
requirements: []
---

# SRS Conventions

This note becomes SRS 1.2 - Document Conventions almost word-to-word.

## 1. Requirement ID Scheme

| Tag | Template Section | Example |
|---|---|---|
| C-n | 2.5 Design and Implementation Constraints | C-2 At most 10,000 quota units per day, no extra GCP projects |
| AS-n | 2.7 Assumptions and Dependencies | AS-1 The user has a Google Account with a YouTube Channel. |
| IF-UI-n, IF-SW-n, IF-COM-n | 3.1, 3.3, 3.4 Interfaces | IF-SW-3 playlistItems.insert |
| FR-n.m | 4.1 to 4.5, inside each 4.x.3 | FR-5.3 The playlist is created only after explicit user confirmation |
| AUTH-n | 4.6.3 | AUTH-2 Write scope is requested only on first playlist creation |
| SK-n.m | 4.7.3 | SK-2.4 The skill never calls create_playlist without a confirmation turn |
| PERF-n, SAFE-n, SEC-n, QA-attr-n | 5.1 to 5.4 | QA-REL-1 Transient errors are retried up to 3 times |
| BR-n | 5.5 Business Rules | BR-3 Confirmation is enforced by the server |
| DATA-n, LEG-n, KB-n | 6.1 to 6.3 | DATA-2 Cached metadata expires after 24 h |
| UC-n | Appendix B | UC-5 Build constrained playlist |
| TBD-n | Appendix C | TBD-4 Default number of results for 4.3 |

IDs are never reused or renumbered. Any dropped requirement is marked **Withdrawn**, not deleted.

## 2. Requirement Record

Every requirement has these fields:

- **ID and one-line title**
- **Statement:** uses "The system shall..." One requirement per sentence. No "and/or", no "etc."
- **Rationale:** why it exists, linking the brief (e.g. "Project Statement, FR-5")
- **Priority:** High, Medium or Low (see section 3)
- **Acceptance criteria:** Given/When/Then, with numbers wherever possible. At least 2 per requirement: one happy path, one edge case.
- **Verification method:** Test, Demonstration, Inspection or Analysis
- **Source note:** a `[[wikilink]]` to at least one brain note
- **Status:** Proposed, Approved, Implemented or Verified

## 3. Priority Rule

Each feature states its priority (High, Medium or Low) in its 4.x.1 section. Every requirement under that feature inherits it unless the requirement states its own priority.

## 4. Wording Rules

- "Shall" is binding, "should" is desirable, "may" is optional. Use them deliberately.
- Banned words: fast, easy, user-friendly, robust, appropriate, efficient. Replace each with a number, e.g. "returns within 3 s at p95".
- Write from the MCP client's point of view. The actor is usually "the AI client" or "the authorised user".

## 5. Marking TBDs (proposal, to confirm)

- In the text, mark the unresolved item with its tag, e.g. "(TBD-4)".
- Every TBD has an entry in Appendix C with an owner and a due date.
- Every TBD is closed or carried forward before v1.0.

## 6. Repo and Workflow

- One GitHub issue per SRS sub-section, labelled `srs` and assigned to its owner.
- One branch and one PR per sub-section, named by template number, e.g. `srs/4.1-similar-videos`, `srs/1.2-conventions`.
- Each PR needs the approval of the reviewer named in the skeleton table.
- SRS text lives in `docs/srs/`, one Markdown file per top-level section (`01-introduction.md` to `06-other.md`) plus one per appendix, stitched into the final SRS.
- Diagrams are code (Mermaid or PlantUML) in the repo, so CI can render and diff them.

## 7. Review Checklist

A reviewer checks that each requirement:

1. has an ID
2. uses "shall"
3. has a number where one is possible
4. has acceptance criteria
5. cites a brain note

## 8. AI Use

- Log every significant AI session as an `ai-session` note: goal, what worked, what failed.
- A human reviews every AI-drafted change, and the author must be able to explain it.
- Never paste API keys, tokens or OAuth client secrets into an AI tool.

## Links

- Related notes: [[ai-session-srs-planning]], [[second-brain-pattern]]
