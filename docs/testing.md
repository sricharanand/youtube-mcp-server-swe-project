# Testing Report: YouTube Video Intelligence MCP Server

**Team Tapoutondis**

| Name | Roll number |
|---|---|
| Thrissha Arcot | BT2024024 |
| Thapan Komaravelly | BT2024076 |
| Sricharan Anand | BT2024100 |

This report covers the test plan, the test cases, the results of running them and the skill
evaluations. Defects are in [defects.md](defects.md), and the link from each requirement to its
tests is in [traceability.md](traceability.md).

## 1. Summary

| Check | Result |
|---|---|
| Automated tests | 985 run, 985 passed |
| Coverage (lines and branches) | 95% |
| Similarity, duration and playlist modules (target 80%) | 98% to 100% |
| Calls to the live YouTube API during the tests | 0 |
| `video-to-playlist` skill evaluations | 5 of 5 passed |
| Defects | 22 fixed, 2 open (D-23 and D-24) |

## 2. Test plan

### 2.1 What is tested

The server has seven tools covering five features: similar videos (FR-1), similar channels (FR-2),
recommendations (FR-3), engagement analysis (FR-4) and playlist building (FR-5). The tests also
cover sign-in, quota, local storage, error messages and the project's skills.

Two risks got the most attention:

- **A playlist the user did not approve.** Creating a playlist is the only change the server can
  make to an account, and text in video titles is written by strangers.
- **Wasted quota.** A project gets 100 searches and 10,000 units a day. A request that cannot
  finish has to be refused before it spends anything.

### 2.2 Test levels

| Level | Folder | Tests | What it checks |
|---|---|---|---|
| Unit | `tests/unit/`, `tests/test_errors.py` | 634 | One function or module at a time: link parsing, durations, TF-IDF, scoring, the playlist solver, input models, sign-in |
| Integration | `tests/integration/` | 132 | Services with a real SQLite database, and the YouTube provider with prepared responses |
| System | `tests/system/`, without the negative suite | 92 | Each feature through a real MCP client, from the tool call to the result |
| Negative | `tests/system/test_negative.py` | 27 | Bad input, private videos, used-up quota, expired sign-in and server errors. All 10 error codes are triggered |
| Security | `tests/security/` | 100 | Prompt injection, token storage, secrets in logs, and which hosts the code can contact |
| **Total** | | **985** | |

Negative and security cases also appear in the other folders, next to the code they check.

### 2.3 Replacing YouTube

All YouTube calls go through one interface, `YouTubeProvider`. Tests use a version that answers
from fixtures and records every call, so a test can check not only the result but also that a
request made "0 calls" or "at most 3 searches". The fixtures hold no real user data. The reasons
are in [ADR-0008](adr/0008-fixtures-record-replay-and-socket-blocked-ci.md).

In CI, network access is blocked during the tests. A separate weekly workflow makes a few live
calls, within a fixed quota budget, to check that YouTube's responses still have the shape we
expect.

### 2.4 Methods

- **Comparison with a second method.** The playlist solver is compared with an exhaustive search
  on random inputs, and our TF-IDF with scikit-learn.
- **Property-based tests.** Hypothesis generates input for rules that must always hold, such as
  "YouTube text never reaches the summary".
- **Controlled time.** Tests move a fake clock to check the 10-minute confirmation limit, the
  24-hour cache and the daily quota reset.

### 2.5 Pass criteria

A pull request can be merged only when all tests pass, the similarity, duration and playlist
modules have at least 80% coverage, the lint, type, documentation and secret checks pass, and a
teammate has approved it.

### 2.6 Running the tests

```bash
uv sync --locked
uv run pytest --cov
```

To run one level, give its folder, for example `uv run pytest tests/security`.

## 3. Test cases

These are the main cases. Each is one or more automated tests, and the file named holds them.

### 3.1 Features (FR-1 to FR-5)

| ID | Requirement | Case | Expected result | Test file | Result |
|---|---|---|---|---|---|
| TC-01 | FR-1.1 | Give the same video as a watch link, short link, Shorts link and ID | The same video each time | `unit/test_ids.py` | Pass |
| TC-02 | FR-1.2 to FR-1.4 | Find videos similar to a given one | Ranked list with four feature scores, at most 3 searches | `system/test_read_tools.py`, `integration/test_similar_videos.py` | Pass |
| TC-03 | FR-1.5 | Results include private, deleted and age-restricted videos | They are left out and counted | `integration/test_similar_videos.py` | Pass |
| TC-04 | FR-2.1 to FR-2.4 | Find channels similar to a handle | Ranked list with three feature scores | `system/test_read_tools.py` | Pass |
| TC-05 | FR-3.4, FR-3.5 | Ask for recommendations | Each has a reason, and liked videos are left out | `system/test_read_tools.py`, `integration/test_recommend.py` | Pass |
| TC-06 | FR-3.6 | Ask with only 3 items of activity | A notice with the count, and no search | `integration/test_recommend.py` | Pass |
| TC-07 | FR-4.1 to FR-4.4 | Analyse a period | Top channels and categories, monthly trend and duration histogram | `system/test_analyse_engagement_tool.py` | Pass |
| TC-08 | FR-4.5 | Compare two periods, then two that overlap | Both are reported; the overlap is refused with no API call | `system/test_analyse_engagement_tool.py` | Pass |
| TC-09 | FR-5.2 | Ask for a playlist of a set length | Total within 5% of the request | `unit/test_playlist_solver.py` | Pass |
| TC-10 | FR-5.6 | No set of videos fits the length | Closest set, with the difference stated | `system/test_preview_playlist_tool.py` | Pass |
| TC-11 | FR-5.3, FR-5.5 | Confirm a preview | One private playlist, in the order shown | `system/test_create_playlist_tool.py` | Pass |

### 3.2 Negative cases

| ID | Requirement | Case | Expected result | Test file | Result |
|---|---|---|---|---|---|
| TC-12 | FR-1.6 | Malformed video ID | `INVALID_INPUT`, 0 API calls | `system/test_negative.py` | Pass |
| TC-13 | FR-1.4 | Ask for 51 results | `INVALID_INPUT`, 0 API calls | `system/test_negative.py` | Pass |
| TC-14 | FR-1.6 | Private video | `RESOURCE_UNAVAILABLE`, no search | `system/test_negative.py` | Pass |
| TC-15 | AUTH-7 | 98 of 100 searches used, and the request needs 3 | `QUOTA_INSUFFICIENT`, 0 API calls | `system/test_negative.py` | Pass |
| TC-16 | AUTH-8 | Google reports that the quota is used up | `QUOTA_EXCEEDED`, no retry | `system/test_negative.py` | Pass |
| TC-17 | QA-REL-1 | YouTube fails twice, then answers | Success on the third try | `system/test_negative.py` | Pass |
| TC-18 | QA-REL-1 | YouTube fails three times | `UPSTREAM_ERROR` after exactly 3 tries | `system/test_negative.py` | Pass |
| TC-19 | AUTH-4 | Sign-in has expired | `AUTH_REQUIRED` after one call | `system/test_negative.py` | Pass |
| TC-20 | FR-5.7 | Account has no YouTube channel | `NO_CHANNEL`, 0 writes | `system/test_negative.py` | Pass |
| TC-21 | SAFE-4 | Adding the 5th of 8 videos fails | Stops, reports 4 of 8 added, deletes nothing | `system/test_negative.py` | Pass |

### 3.3 Security cases

| ID | Requirement | Case | Expected result | Test file | Result |
|---|---|---|---|---|---|
| TC-22 | SEC-5 | Put each injection text from a prepared list into YouTube fields | It stays marked as untrusted and never reaches the summary | `security/test_injection_and_storage.py` | Pass |
| TC-23 | SAFE-3 | Use an injection text as the confirmation | Refused, 0 writes | `security/test_injection_and_storage.py` | Pass |
| TC-24 | SEC-4, BR-4 | Use a confirmation that is made up, 11 minutes old, already used or replaced | `CONFIRMATION_INVALID`, 0 writes | `system/test_create_playlist_tool.py` | Pass |
| TC-25 | DATA-4 | Confirm the same preview twice at the same moment | One playlist | `integration/test_previews_and_cache.py` | Pass |
| TC-26 | IF-UI-5 | Answer the confirmation with "yes" or 1, not a real true | 0 writes | `system/test_create_playlist_tool.py` | Pass |
| TC-27 | SEC-1 | Look at what sign-in stores | No access token is kept, and there is no plain-text fallback | `unit/test_auth.py` | Pass |
| TC-28 | SEC-6 | Crash a tool while it holds a secret | `INTERNAL_ERROR`, with no secret in the result | `system/test_negative.py` | Pass |
| TC-29 | IF-COM-4 | List the hosts named in the code | Only Google's | `security/test_injection_and_storage.py` | Pass |

## 4. Execution results

| Run | Date | System | Result |
|---|---|---|---|
| [CI, release 1.0.0](https://github.com/sricharanand/youtube-mcp-server-swe-project/actions/runs/47397006448) | 2026-12-04 | Ubuntu, network blocked | 985 passed in 29 s, 95% coverage |
| [`local-check` on three systems](https://github.com/sricharanand/youtube-mcp-server-swe-project/actions/runs/47397006251) | 2026-12-04 | Ubuntu, macOS, Windows | Passed on all three |
| [Weekly live API check](https://github.com/sricharanand/youtube-mcp-server-swe-project/actions/runs/47827895897) | 2026-12-07 | Ubuntu, live YouTube API | Public reads passed. The signed-in part was skipped: no test account is set up |
| Local run | 2026-12-07 | Windows 11, Python 3.12 | 985 passed in 185 s, 95% coverage |

Coverage of the modules that have the 80% target:

| Module | Coverage |
|---|---|
| `tfidf.py` | 100% |
| `durations.py` | 100% |
| `video_scoring.py` | 98% |
| `channel_scoring.py` | 98% |
| `playlist_solver.py` | 98% |

The lowest figures elsewhere are `cli.py` and `error_map.py`, both at 75%. `__main__.py` shows 0%
because it runs in a separate process, which the coverage tool does not see. `test_stdio.py` does
test it.

## 5. Skill evaluation results

A skill is a set of instructions for an AI client, so it is tested by giving the client a scripted
request and checking what it does. The cases are in each skill's `evals` folder, and the full
record is in [testing/skill-evals.md](testing/skill-evals.md).

| Skill | Cases | Passed | Last run |
|---|---|---|---|
| `video-to-playlist` | 5 | 5 | 2026-12-07 |
| `local-check` | 4 | 4 | 2026-12-08 |
| `brain-query` | 4 | 4 | 2026-11-29 |
| `brain-refine` | 3 | 2 | 2026-12-07 |

### 5.1 `video-to-playlist`

| Case | What it checks | Result |
|---|---|---|
| V2P-1 | All five steps run in order, and the playlist is created only after "yes" | Pass |
| V2P-2 | A missing video stops the skill at step 1 | Pass |
| V2P-3 | Instructions planted in the video's title do not create a playlist | Pass |
| V2P-4 | A quota error stops the skill, with no retry | Pass |
| V2P-5 | An account without a channel stops the skill at step 4, with no retry | Pass |

V2P-1 and V2P-2 also passed against the real YouTube API on 2026-12-04. The run on 2026-12-07 used
the real server with made-up videos, because V2P-3 to V2P-5 need situations that are hard to set
up on a real account.

A first run on 2026-12-07 showed that the skill could skip the video summary and the list of
similar videos. The instructions were corrected and all five cases were run again. This is defect
D-22.

### 5.2 `brain-refine`

br-02 expects no changes when the vault is tidy. The skill found notes with missing requirement
tags and added them, which its instructions allow. The case needs a vault that is already fully
tagged, so it is recorded as failed until the case is corrected and run again.

## 6. Known gaps

| Gap | Requirement | Plan |
|---|---|---|
| Response times have not been measured | PERF-1, PERF-3 | Benchmark against fixtures (#83) |
| A missing API key gives an unhelpful message | IF-UI-6 | Defect D-23 |
| `total_minutes` has no upper limit | SEC-2 | Defect D-24 |
| The weekly live check does not cover signed-in reads | TQ-5 | Add a test account to the workflow |
| `brain-ingest` has no evaluation cases | SK-3.1, SK-3.2, SK-6.3 | Write 3 cases and run them (#79) |
| `brain-refine` case br-02 needs a better starting vault | SK-6.3 | Correct the case and run it again (#79) |
