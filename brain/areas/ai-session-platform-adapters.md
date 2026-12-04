---
title: "AI session record: platform adapters, storage, sign-in and docs"
type: area-note
author: Thrissha Arcot
status: reviewed
created: 2026-11-29
source: team
requirements: [QA-OBS-1, SEC-6, IF-SW-6, IF-SW-7, IF-SW-8, AUTH-7, QA-REL-1, SEC-1, DATA-6, LEG-6, SK-5.1]
---

# AI session record: platform adapters, storage, sign-in and docs

## Tool
Claude Code (Claude Sonnet 5.5) in VS Code, working in my clone.

## What I asked for
Go through the plan documents and do every one of my tasks that does not wait on pending work.

## What the AI produced
- Logging with redaction, SQLite cache, quota ledger and preview store, cost model and pre-flight.
- Google and fixture providers, retry, error mapping, OAuth sign-in, keyring store, `ytintel` CLI.
- Fixture recorder and scrubber, part of the security suite, `brain-query` skill, ADR-0006, setup and privacy docs.

## Checked, and not checked
The two "not" lines below record the first part of the session. Later commits in
#135 added the `brain-query` eval run (`docs/testing/skill-evals.md`), spikes S4 and
S5 ([[youtube-api-error-reasons]]), ADR-0007, 0008 and 0011, and a real sign-in.

- Run locally on Windows with Python 3.12: ruff, mypy, import contracts, pytest, validators, Markdown lint.
- Not run: any real Google call, a real sign-in, a live recording, the `brain-query` eval cases, a Claude Desktop connection.
- Not done: spikes S4 and S5, the client-timeout test of [[oauth-on-stdio-spike]], ADR-0007, 0008 and 0011.

## What failed
- `uv sync` could not replace files inside OneDrive, so a temporary environment outside it was used.
- Python on Windows has no time zone database; `tzdata` was added.
- The first channel mapping was written before #105's review added `Channel.uploads_playlist_id`, so it dropped a required field. The fix was to ask for `contentDetails` on every `channels.list` call, with the UC-to-UU rule as a fallback. Copying a contract file from an open PR instead of waiting for it to merge is what hid this for a day.

## Reviews and merges on 29 November
Also in this session: reviews of #118, #121, #123 to #127, and comments on #105, #108, #122 and #21; #98, #113, #114, #117 to #119, #121, #123 and #118 merged. Squash-merging #123 left Thapan's three stacked PRs conflicting, which is the cost of stacking PRs on a squash-only repository: each one carries the pre-squash copy of its parent's commit.

## Decisions the AI made that need review
- Our own loopback listener instead of `run_local_server`.
- `sign_in_url` added to the allowed error details.
- Page caps on user data: 4 pages of likes, 4 of subscriptions, 5 playlists of 50 items.
- Cached metadata is deleted after 24 hours.
- Rate-limit reasons map to INTERNAL_ERROR until spike S4 closes.

## Links
- Related notes: [[oauth-on-stdio-spike]], [[youtube-quota-costs]], [[ai-session-repo-skeleton-and-ci]]
- Issues: #38, #43, #44, #45, #46, #47, #48, #49, #50, #51, #52, #53, #54, #82, #89
- PRs: #128 (logging), #130 (storage and quota), #131 (Google provider), #132 (sign-in), #133 (CLI and fixtures), #134 (security), #135 (this note and the docs)
