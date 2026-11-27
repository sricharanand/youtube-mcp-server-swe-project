---
title: "AI session record: repo skeleton, CI, config and Spike S1"
type: area-note
author: Thrissha Arcot
status: reviewed
created: 2026-11-27
source: team
requirements: [QA-PORT-1, SEC-3, SEC-7, TQ-5, IF-COM-1, IF-COM-3]
---

# AI session record: repo skeleton, CI, config and Spike S1

## Tool
Claude Code (Claude Opus 5.5, then Claude Sonnet 5.5) in VS Code, working in my clone.

## What I asked for
Do the tasks assigned to me in Sricharan's message: repo skeleton, CI, spikes S1, S4 and S5, config loader, and open the PRs.

## What the AI produced
- Repo skeleton (#23), CI workflow (#24) and config loader with tests (#42).
- Offline experiment on the OAuth library, written up in [[oauth-on-stdio-spike]] (#26).

## Checked, and not checked
- Run locally on Windows: ruff, mypy, import contracts and pytest. The workflow passed actionlint.
- Not run locally: the pre-commit hooks and the link check.
- Not done: spikes S4 (#29) and S5 (#30) need real API calls; S1 still needs a client timeout test and ADR-0006.

## Corrections during the session
- `ruff format` rewrote a code block in a brain note; reverted, and `brain/` is now excluded from ruff.
- A commit from `main` picked up `__pycache__` files; amended before pushing.

## Follow-up after review (2026-11-27)
- Claude Code (Claude Sonnet 5.5) addressed the review comments on #99, #101 and #102.
- Python floor lowered to 3.11 as the team asked (dev and CI stay on 3.12); numpy pinned to 2.4.6 for this.
- Pre-commit hooks now run and pass.
- Config loader: fixed refusal of the default dirs when the home folder is a git repository.
- Re-ran S1 offline to check the bind address and which loggers see secrets.

## Decisions the AI made that need review
- Python 3.12 for dev and CI.
- Several Markdown lint rules are off so that existing notes pass.

## Links
- Related notes: [[oauth-on-stdio-spike]], [[ai-session-srs-planning]]
- Issues / PRs: #23, #24, #26, #42, #99, #100, #101, #102
