---
title: "Stage 3 review: testing"
type: project-note
author: Thrissha Arcot
status: reviewed
created: 2026-12-07
source: team
requirements: [KB-5, TQ-1, TQ-2, TQ-3, TQ-4, TQ-5, TQ-7, TQ-8, SE-5]
---

# Stage 3 review: testing

Written on 2026-12-07 from the test runs, the reviews and the defect log. The full results are in `docs/testing.md` and the defects are in `docs/defects.md`.

## What we delivered
- 985 automated tests: unit, integration, system, negative and security. All pass, with 95% coverage.
- The `video-to-playlist` skill, with all 5 evaluation cases run.
- A defect log with 22 fixed and 2 open defects, and a traceability matrix built from the test markers.

## What worked
- **One interface for YouTube.** Every test uses made-up or recorded data behind the same interface, so CI never calls YouTube and can check exact call counts, such as "0 writes".
- **Reviewers trying to break the code.** Most defects were found by running odd input against a pull request. The most serious one, a confirmation that accepted the text "yes" in place of a real true, was found this way in #165.
- **Testing against a second method.** The playlist solver is compared with an exhaustive search, and our TF-IDF with scikit-learn ([[tf-idf-cosine-similarity]]).
- **Planting hostile text.** The injection tests and evaluation V2P-3 show that text in a video title cannot create a playlist ([[prompt-injection-and-confirmation]]).

## What did not work
- **Skill evaluations were left late.** Three of the five `video-to-playlist` cases waited for a way to run the server on made-up data. Once `scripts/eval_server.py` existed, they took minutes, and they showed that the skill sometimes skipped its first two steps.
- **The matrix was empty until the end.** The tests had requirement markers from the start, but nothing collected them.
- **Gaps remain.** Response times (PERF-1) have not been measured, `brain-ingest` has no evaluation cases, and there is no `AGENTS.md`.

## What to change
- Run a skill's evaluation cases in the pull request that changes the skill.
- Rebuild the matrix whenever tests are added.
- Fix D-23 first. A new user with a missing API key is told only to try again later.
- Measure response times before the final review.

## Links
- Related notes: [[stage-2-review]], [[youtube-quota-costs]], [[ai-session-d6-channels-recommend-engagement-ci]]
- Issues / PRs: #78, #79, #80, #81, #82, #83, #85, #93, #134, #157, #161, #162, #165, #166, #167, #176
