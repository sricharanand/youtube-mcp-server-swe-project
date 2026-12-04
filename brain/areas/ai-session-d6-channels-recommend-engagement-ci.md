---
title: AI session, 30 Nov - 1 Dec 2026 (channel scoring, recommender, engagement, PR queue, live-API and OS CI)
type: ai-session
author: Sricharan Anand
status: draft
created: 2026-12-01
source: Claude chat (the AI ran ruff, mypy and pytest on its own drafts in a scratch copy of the repo; the project's CI and my local runs were done by me)
requirements: [FR-2.1, FR-3.1, FR-4.1, FR-4.2, FR-4.3, FR-4.4, FR-4.5, FR-4.6, AUTH-7, PERF-2, SEC-2, TQ-5, TQ-6, QA-PORT-1, SE-3, KB-7, KB-9]
---

# AI session, 30 Nov - 1 Dec 2026 (channel scoring, recommender, engagement, PR queue, live-API and OS CI)

## Goal
- Write the remaining domain and service files: channel scoring and `find_similar_channels` (#45), the recommender and `recommend_videos` (#46), and engagement analytics (#47).
- Review, approve and merge the team's PR queue, and resolve my own merge conflicts.
- Add the weekly live-API workflow (#84) and the three-system OS matrix (#96).
- Update the list of files I have to be able to explain at the viva.

## What worked
- Tests came from the acceptance criteria first, then the code. Each file went through `ruff`, `mypy` and `pytest` before its PR. For #47 that gave 39 new tests: the bucket edges from FR-4.4 (PT4M59S, PT5M, PT19M59S, PT25M, PT1H each in a different bucket), a video that is both liked and in a playlist counted once, ties, empty periods, UTC day boundaries and overlapping periods.
- Call counts are asserted, not assumed: the engagement service makes 0 searches and 0 writes, one `get_videos` call for both periods, and 0 API calls when a period is bad (checked through the fixture provider's call log).
- Bad input is rejected before quota is reserved, so a mistyped period costs nothing (AUTH-7).
- The live-API script has a fixed budget (3 searches and 45 units reserved (every call retried twice), cap 10 and 1,000), never asks for a write scope, and its drift check was tried by removing a field from a recorded response.
- Review checklists per PR again found real points. The PR queue (#132 to #155) was reviewed and merged in order.

## What failed or needed correcting
- `recommender.py` imported `document_tokens` from `video_scoring`, which existed only in an unmerged PR. mypy caught it. The fix was a five-line public wrapper in the #46 PR.
- I put the plan number in a PR as `Closes #45`, which is a different issue. Board numbers differ from plan numbers (#45 is #60 on the board), so every PR needs the board number.
- A `git push` was rejected as non-fast-forward because my local branch lacked a teammate's commits. The fix was fetch, reset to the remote branch, merge `main`, resolve `log.md`, push without force.
- Two `tools.py` merges went wrong in the AI's guidance. First a duplicate import and an unclosed `cost_note=(` left a syntax error. Then taking one side wholesale dropped the other PR's `cost_note` and `QUOTA_COSTS`. I aborted the rebase and redid the merge. The final resolution was `handler=_create_playlist` with `cost_note=""`.
- Stacked PRs: the base of the upper PR was locked while it was in a stack, and squash-merging the bottom PR left the old commit on the upper one. I removed it from the stack, retargeted to `main`, ran `git rebase --onto origin/main <old commit>` and pushed with `--force-with-lease`.
- The AI first suggested a `reset` for the "diverged, 2 and 2 commits" status after a rebase, then corrected itself after seeing the logs: that status is expected after a rebase.
- Spec mismatch found while writing #96: the plan says `local_check.py --no-live`, but the script has no such flag. It makes 0 API calls anyway, so the workflow runs it as is.
- The PR description was first written in a made-up format. The repo has a template (`.github/pull_request_template.md`); the AI should have read it first, and I asked for it to be redone.
- Output schema gap: `AnalyseEngagementOutput` has no per-count difference fields, so FR-4.5 ("difference in each count") is not in the schema. The contract is frozen, so I raised it in the PR instead of changing it.
- Drift was reported as PASS when no live response had been compared. It now reports SKIPPED.
- The report and the issue body weren't redacted. redact() now runs on every detail.
- The docstring claimed the ledger would stop an over-budget call, which it doesn't. The docstring was corrected.
- `analyse_engagement` accepted any period length: `0001-01-01` to `9999-12-31` gave about 120,000 monthly entries. It now has a 36-month cap (`MAX_PERIOD_MONTHS`), added after the #157 review.
- The 200-likes and 200-subscriptions read limits were not documented. They are now in the service docstring (both fixes are in 977f7c7).

## What I checked myself
- I read each AI-drafted file and can explain it: the channel score, the recommender's weights, why top lists are sorted by (count, id), why the default period is 12 calendar months including the current one, and the order validate, reserve, fetch in the service.
- - I ran lint, types and tests locally and CI before each merge. The OS matrix has run on GitHub (Ubuntu, macOS and Windows, all green, on #159 and on this PR's earlier commits). The live-API workflow has not run yet because the API key secret is not set; I will add its result here.
- No secrets, tokens or credentials were pasted into the AI tool. The live-API secrets are set only as GitHub Actions secrets.

## Decisions recorded
- Default engagement period: 12 calendar months including the current month, so the monthly trend always has 12 entries.
- `excluded_videos` counts liked-in-period videos that are missing, not public, or have a duration of 0 or less (FR-4.4).
- The liked playlist's `added_at` is read as the like date (TBD-7, still unconfirmed).
- The OS matrix is a separate workflow, so its jobs are not required checks.

## Follow-ups
- Raise the missing difference fields (FR-4.5) for SRS v1.1 or a schema amendment.
- Wire the four service-layer tools and the real sign-in; then tag `v0.2.0` and `v1.0.0-rc1`.
- Add the first live-API run and the OS matrix results to this note.

## Links
- Related notes: [[ai-session-2026-11-27-domain-core]], [[tf-idf-cosine-similarity]], [[youtube-quota-costs]]
- Issues / PRs: #84 (live-API workflow), #47, #60, #61 (channel scoring and recommender), #154, #155
