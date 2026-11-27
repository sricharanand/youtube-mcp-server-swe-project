---
title: "AI session record: MCP layer, contracts, local-check, validators and diagrams (D0 to D3)"
type: area-note
author: Thapan
status: reviewed
created: 2026-11-28
source: team
requirements: [KB-9, IF-SW-5, IF-UI-6, QA-USE-1, SEC-6, C-6, SE-6, SE-2, SK-1.1, SK-1.2, SK-6.1, SK-6.2, SK-6.3, KB-1, KB-2, KB-3]
---

# AI session record: MCP layer, contracts, local-check, validators and diagrams (D0 to D3)

## Tool
Claude Code in VS Code (Claude Sonnet 5.5, then Claude Opus 5.5), working in my clone, 25 to 28 November. No API keys, tokens or client secrets were pasted or used.

## Goal
Do my D0 to D2 tasks from the work plan: Spike S2 follow-ups in `app.py`, error results (#61), the architecture document (#10) and ADR-0001, the contract freeze (#13), the `local-check` skill (#16), the SKILL.md and brain validators (#3), and the design diagrams (#11). Also ingest two research notes and review teammates' PRs.

## What the AI produced
- `ok_result`, a placeholder `get_quota_status` and a protocol-version log line in `app.py` (#22).
- Error catalogue: 10 codes from SRS Table 4.6-A, `YtIntelError`, messages, the error-result converter and a catch-all tool wrapper, with tests (#97).
- ADR-0001, ports and adapters (#104); review fixes to `architecture.md` (#96).
- Contract freeze: `domain/models.py` and 6 ports, with guard tests (#105).
- `local-check` skill, its script and 4 scripted eval cases (#106).
- `validate_skills.py` and `validate_brain.py` with tests, plus the vault fixes they found (#107).
- Class, solver activity and FR-1 sequence diagrams in `architecture.md` (#108).
- Notes: [[mcp-architecture-overview]], frontmatter and filing fixes to [[mcp-sdk-v2-notes]] and [[adr-0005-notes]].
- Written reviews of #98 and #100.

## Checked, and not checked
- Run locally on macOS: ruff, mypy `--strict` on `domain/` and `ports/`, import contracts, and pytest with the network blocked, on every code branch.
- `local-check` reported overall PASS; all 4 eval cases matched; both validators report OK on the vault.
- Error results tested through an in-memory MCP client, including a crash with a fake secret in the exception text.
- All 7 Mermaid diagrams rendered with mermaid-cli, and each inline copy matches its `.mmd` file.
- Not done: the real Claude Desktop test (which protocol version Desktop uses), `local-check` on Windows, and the Markdown lint, which arrives with #100.

## What worked
- Stacking #105, #106 and #107 on the skeleton PR (#99), so the real ruff, mypy and import-linter config checked the code before review.
- Writing tests that pin the safety rules: the provider has only 2 write methods, YouTube text is always `Untrusted`, and tokens never appear in `repr` or in error results.
- Running the new brain validator on the real vault found 5 real problems before it reached CI.

## What failed, and how it was corrected
- The first ingest fetched the web page itself instead of using pasted text, as brain-ingest requires. I checked the note against the page.
- A log line was appended to a `log.md` with no final newline, so it ran into the previous line. It was split before commit.
- The plan said to copy "Table 3.1-B" word for word. SRS v1.1 has Table 4.6-A instead, and it gives next steps but no messages. The AI drafted the 10 messages, recorded them in `docs/requirements-detail.md`, and I approved them.
- The first `pyproject.toml` (#97) clashes with the skeleton's (#99). It must be dropped when #97 is rebased.
- A Python cache file was committed in #22. It was removed, and `__pycache__/` is now ignored.
- Test values that looked like real Google tokens could set off the secret scanner. They were replaced with plain fake values.
- The first class diagram was hard to read; a top-to-bottom layout fixed it.
- The `02` architecture document was not in the repo, so the contract was drawn from the SRS (Table 3.3-A, 3.3-B, 6.1) and ADR-0009 instead.

## Decisions the AI made that need review
- YouTube text is wrapped in `Untrusted(text=...)`; port methods are synchronous; `domain/` uses frozen dataclasses, not Pydantic (#105).
- Exception name `YtIntelError`; error values go in an allow-listed `details` field, not in the sentences; the `INVALID_INPUT` next-step wording (#97).
- The solver diagram assumes "most relevant set within 5%" and TF-IDF ranking by topic (#108).
- `[[agent-skills-format]]` links were removed because the file is in the hidden `.claude/` folder (#107).

## Known gaps
- A crash still writes the exception text, which could hold a secret, to the stderr log until the redaction filter lands (#54, SEC-6).
- The FR-3 first sign-in sequence was not drawn: SRS 4.6.2 and AUTH-4 disagree on what happens without a token. Waiting on spike S1 (#102).

## Review
I read every change before committing it and can explain each one. Teammates review all of it through the PRs listed above.

## Links
- Related notes: [[ai-session-srs-planning]], [[srs-conventions]], [[mcp-sdk-v2-notes]], [[adr-0005-notes]]
- Issues / PRs: #22, #96, #97, #98, #100, #104, #105, #106, #107, #108
