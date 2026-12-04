---
title: "Spikes S4 and S5: real error reasons and the real cost of one FR-1 run"
type: resource-note
author: Thrissha Arcot
status: reviewed
created: 2026-11-29
source: live YouTube Data API v3 calls from our own project key, 2026-11-29
requirements: [AUTH-7, AUTH-8, IF-SW-5, IF-SW-7, PERF-2, TBD-12]
---

# Spikes S4 and S5: real error reasons and the real cost of one FR-1 run

## Summary
Run against the live API with our own key on 29 November, within a declared budget. One
FR-1-style run (seed lookup, 2 searches, hydrate the candidates) really cost **2 searches
and 3 units**, against a worst case of 3 and 5, so the estimate in `cost_model.py` is
right and not generous. Four error cases were seen for real, and two of them contradicted
what the code assumed. The rate-limit reasons behind TBD-12 remain unconfirmed, because
provoking them means spending the day's 10,000 units.

## What we saw

| Case | HTTP | `reason` | Our code |
|---|---|---|---|
| Unknown video ID | 200 | - | Left out of the response, not an error |
| Unknown channel ID | 200 | - | Left out of the response |
| Unknown `@handle` | 200 | - | Empty `items`, so `None` |
| Unknown legacy username | 200 | - | Empty `items`, so `None` |
| Wrong or missing API key | 400 | `badRequest` | INTERNAL_ERROR |
| Bad region code | 400 | `invalidRegionCode` | INTERNAL_ERROR |
| Empty search query | 200 | - | 50 arbitrary videos, and 1 search spent |

## What this changed

- **An empty search query is not refused by YouTube.** `search.list` with `q=""` answers
  200 with 50 unrelated videos and costs one of the day's 100 searches. A query builder
  that produced an empty string would therefore spend quota and return noise, and nothing
  downstream could tell. The adapter now raises INVALID_INPUT before the call.
- **A wrong API key is a 400, not a 401 or 403.** The user-visible result is
  INTERNAL_ERROR, which tells someone who mistyped their key nothing useful. Worth a
  dedicated message once the config error path is revisited.
- **"Not found" is not an error for any of the four lookup methods.** The adapter already
  assumed this; now it is confirmed rather than hoped.

## Still open (TBD-12)

`quotaExceeded`, `rateLimitExceeded` and `userRateLimitExceeded` are still taken from the
documentation. Confirming them means exhausting a bucket on purpose: 100 searches would do
it for the search bucket and is affordable on a spare day, but the units bucket is 10,000
and would cost the project its working quota. Until one is seen, a 403 whose reason is not
in the table stays INTERNAL_ERROR rather than claiming a cause we have not observed, and
`docs/tools.md` lists `QUOTA_EXCEEDED` for tools that cannot currently return it.

## Method, for anyone repeating this

`scripts/record_fixtures.py` refuses to start without `--budget-searches` and
`--budget-units` and stops before exceeding them, so a repeat run cannot eat the day's
quota. Responses are scrubbed in memory and the raw ones never touch disk. The whole
exercise, both scenarios plus a probe, cost 3 searches and 11 units.

One finding about the recorder itself: the fixtures it commits keep real video IDs,
titles and descriptions, since those are public and make the fixtures realistic. Channel
IDs, channel names, handles, URLs and e-mail addresses are all replaced. The YouTube API
Services Developer Policies ask that stored API data be refreshed or deleted within 30
days, which is worth a team decision before `v1.0.0`: either scrub video IDs and titles
too, or treat the recorded cassettes as temporary and delete them at the end.

## Links
- Related notes: [[youtube-quota-costs]], [[youtube-api-resources-and-fields]], [[oauth-on-stdio-spike]]
- Issues / PRs: #29, #30, #46, #47, #131
