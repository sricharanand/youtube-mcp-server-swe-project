---
title: "AI session record: integration fixes, reviews, result envelope, input models, troubleshooting and walking skeleton (D3)"
type: area-note
author: Thapan
status: reviewed
created: 2026-11-28
source: team
requirements: [KB-9, KB-8, IF-UI-1, IF-UI-2, SEC-5, SEC-2, SEC-6, IF-SW-2, IF-SW-4, SAFE-2, QA-USE-1, IF-UI-6, IF-COM-1, AUTH-6, AUTH-7, DATA-2, DATA-3]
---

# AI session record: integration fixes, reviews, result envelope, input models, troubleshooting and walking skeleton (D3)

## Tool
An AI coding assistant in VS Code, working in my clone on 28 November (D3, Stage 2 day). It ran the project's own checks locally and used `gh` for PRs and reviews. No API keys, tokens or client secrets were pasted or used.

## Goal
Get my open PRs merged after the skeleton (#99) and CI (#100) landed, review teammates' PRs, and do my D3 tasks: the result envelope (plan task #60), the input models (#63), `docs/troubleshooting.md` (#101a) and the unblocked part of the walking skeleton (#17).

## What the AI produced
- **Integration:** removed the temporary `app.py` exclusions and fixed the ruff errors after rebasing #97. Rebased #105, #106, #107 and #108 off the old skeleton branch onto main and retargeted them. Rebased #109 after #102, keeping both sides of the `index.md` and `log.md` conflicts.
- **Review fixes:** for #105, `ReservationId` with `try_reserve` / `record` / `release`, `cacheable` on `get_videos` and `get_channels`, `resolve_username`, and the TBD-7 wording, with guard tests. For #106, loopback-only sockets so local-check passes on Windows. Small fixes for the review comments on #110, #111 and #112.
- **#110:** `server/envelope.py`. A 1-to-3-part summary that may never contain text from an `untrusted` field, plus the IF-UI-2 formatters, with Hypothesis property tests.
- **#111:** `server/inputs.py`, one model per tool, with `parse_arguments()` mapping every validation failure to `INVALID_INPUT` without repeating the value.
- **#112:** `docs/troubleshooting.md` for all 10 codes, the 7-day sign-in limit and the quota reset, with a test that keeps it in step with `messages.py`.
- **#114:** `python -m ytintel`, a system test that records the server's raw stdout and checks every line is JSON-RPC, and the Claude Desktop section of `docs/setup.md`.
- **Reviews:** written reviews of #101 (config loader) and #113 (validators in CI), and a merge-order plan for all open PRs.
- **Notes:** this note and [[mcp-sdk-argument-validation]].

## Checked, and not checked
- Run locally on macOS for every branch: `pre-commit run --all-files`, pytest with CI's `--disable-socket --allow-unix-socket`, and `pymarkdown` with the CI config for docs. After each branch was updated onto main, CI was green on #105, #106 and #109 to #112.
- The SDK behaviour in [[mcp-sdk-argument-validation]] was run against `mcp` 2.3.0, including a middleware that answers a bad call itself.
- `uv --directory <clone> run ytintel-mcp`, as written in `setup.md`, was started from another folder and answered `get_quota_status` over stdio.
- The stdout test was checked against a server that prints one stray line: it catches it.
- Not done: the real Claude Desktop check for #17, and local-check on Windows (Thrissha tested the fix there).

## What worked
- Hypothesis found a real gap in the envelope check. A title respaced with a control character slipped past an exact comparison. The check now ignores case and whitespace.
- Probing the SDK before designing #111 showed that its own argument check bypasses our error format. That changed the design: our models are the single source, and #69 puts them in a middleware.
- Checking a test can fail (the stray-stdout server) showed the SDK client tolerates bad stdout, which is why the test records raw bytes.
- Reading the CODEOWNERS file and the `main` ruleset explained why #105 and #113 stayed blocked after approval.

## What failed, and how it was corrected
- `ruff format .` would also have rewritten an untracked Markdown file, because ruff formats code blocks in Markdown. Ruff was then run only on named tracked files.
- A shell loop failed because zsh doesn't split words the way bash does. It was rewritten with a function.
- A chained command pushed the #106 fix before its socket probe passed. The probe itself was wrong: pytest-socket raises `SocketConnectBlockedError`, not `SocketBlockedError`. The external connection was in fact blocked, so the pushed fix was correct.
- First drafts of two tests had wrong assumptions: one sent an unknown argument to tools with required ones, and one Hypothesis strategy measured length differently from the check. Both were fixed in the tests, not the code.
- The playlist cost in #112 missed the 1-unit channel check (1 + 50 + 50·n). It was a team decision that wasn't written down anywhere the AI could read. Thrissha caught it in review.
- Plan task numbers were used as GitHub references (#62 for tool registration, which is issue #69). The notes now say "plan task #62, issue #69".

## Decisions the AI made that need review
- The summary check skips untrusted strings shorter than 12 characters, and counts summary parts, not sentences (#110).
- `compare_period` alone compares with the default last 12 months. Titles are at most 150 characters, tokens at most 128, and the language-code pattern is ours. Dates must be plain `YYYY-MM-DD` text. An unknown argument is reported as `field: "arguments"` (#111).
- `setup.md` was created with only the Claude Desktop section, inside Thrissha's #89 (#114).

## Known gaps
- The input-validation middleware isn't written yet (#69). Until then, the SDK's own message answers bad arguments.
- The paginated reads in #105 still have no stated page cap, and the cost model needs one.
- A missing API key or client secret raises `ConfigError`, which `tool_boundary` reports as `INTERNAL_ERROR` (the follow-up from #101).
- The sign-in wording in `troubleshooting.md` waits on the client-timeout result in #26.
- Crash text in the stderr log isn't redacted yet (#54, SEC-6).

## Review
I read every change before it was committed and can explain each one. Teammates review all of it through the PRs listed above.

## Links
- Related notes: [[ai-session-mcp-layer-d0-d3]], [[mcp-sdk-argument-validation]], [[mcp-sdk-v2-notes]], [[prompt-injection-and-confirmation]]
- Issues / PRs: #26, #54, #69, #97, #101, #105, #106, #107, #108, #109, #110, #111, #112, #113, #114
