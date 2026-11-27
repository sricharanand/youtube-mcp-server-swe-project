---
title: AI session, 25-27 Nov 2026 (repo setup, PR reviews, domain core)
type: ai-session
author: Sricharan Anand
status: draft
created: 2026-11-27
source: Claude chat (no code run by the AI)
requirements: [KB-7, KB-9, FR-1.1, FR-1.6, FR-2.1, FR-2.6, FR-1.7, FR-1.3, FR-2.3, FR-4.4, SEC-2, SK-4.1, SK-4.2, SE-3]
---

# AI session, 25-27 Nov 2026 (repo setup, PR reviews, domain core)

## Goal
- Set up GitHub (rules, CODEOWNERS, templates, labels, issues, board) as repo owner (D0-D1).
- Review teammates' PRs (#96, #97, #99 to #102) and fix review comments on my own (#98, #21).
- Write the first domain files (`ids`, `durations`, `text`, `tfidf`), the `brain-refine` skill and ADRs 0002, 0003, 0012 (D2).

## What worked
- Step-by-step GitHub setup: the ruleset, a direct push to `main` was rejected (screenshot kept for KB-7), and the PR approval flow was tested.
- A script created all 73 issues with owners, labels and milestones; a dry run (`DRY=1`) was checked first.
- Review checklists per PR (what to look for in Files changed) found real points: `token.json` vs `token*.json` in `.gitignore`, `requires-python` 3.12 vs SRS 2.4's 3.11, error wording that should match Table 3.1-B, the stdout and log leak in the OAuth spike.
- Tests were written first from the SRS acceptance criteria. `ids`: 31 passed. `durations`, `text` and `tfidf`: all pass locally (`pytest` in a plain venv with `PYTHONPATH=src`).
- ADR drafts took their decisions from the plan, which kept them consistent with the SRS.

## What failed or needed correcting
- The AI first called the "8 videos = 450" figure in the architecture doc a defect. It is a correct quote of IF-SW-1.6 in SRS v1.0. The real issue is that the cost becomes 451 (1 + 50 + 50 x n, channel check costs 1 unit) in SRS v1.1.
- GitHub issue numbers were guessed by counting from the script order, so branch names had to be checked against the Issues list.
- Not yet verified: `ruff`, `mypy --strict` and `pre-commit` have not run on the new files; the `req` marker is unregistered until #99 merges (4 `UnknownMarkWarning`s); the `brain-refine` evals have not been run.
- The first `ids.py` import did not resolve in the editor because there is no installed package until #99 lands.

## What I checked myself
- I read the diffs of the teammate PRs and the review fixes before posting.
- I read each AI-drafted file and can explain it: exact-host allow-list in `ids`, summing seconds before formatting in `durations`, the smoothed idf and the zero-vector rule in `tfidf`, and the 70/60/58 example against greedy in ADR-0003.
- No secrets, tokens or credentials were pasted into the AI tool.

## Follow-ups
- Run ruff, mypy and pytest through `uv` after #99 and #100 merge, then open the PRs for the four domain files.
- Run the `brain-refine` evals by hand and record them in `docs/testing/skill-evals.md` before the Stage 2 submission.

## Links
- Related notes: [[second-brain-pattern]], [[tf-idf-cosine-similarity]], [[youtube-api-resources-and-fields]]
- Issues / PRs: #35 (ADR issue), #98 (ADR-0009), #21, #99, #100, #101, #102, plus issues #55, #56, #57, #58, and #37 for the files above