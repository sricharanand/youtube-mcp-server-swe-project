---
title: AI Session - SRS Planning and First Research Notes
type: area-note
author: Sricharan Anand
status: reviewed
created: 2026-11-08
source: team
requirements: []
---

# AI Session - SRS Planning and First Research Notes

## Goal
Understand the project documents, plan my share of the SRS, and draft the first notes for the brain. Tool: Claude (claude.ai chat). No secrets or tokens were pasted.

## What was done
- Summarised the project statement and the SDLC document.
- Planned the two-day SRS schedule and the dependencies on teammates.
- Drafted [[srs-conventions]], edited by hand and merged in an earlier PR.
- Drafted [[youtube-api-missing-endpoints]] and [[youtube-quota-costs]] after checking YouTube's official revision history and quota pages.

## Additional quota findings
- Person B's research, checked on 2026-11-08 against https://developers.google.com/youtube/v3/determine_quota_cost, reports a default allocation of 10,000 units per project per day for general endpoints.
- `search.list` and `videos.insert` have separate buckets of 100 calls per day, with 1 unit per call according to the source. The project's Cloud Console Quotas page must confirm the applicable model because the course work plan and third-party guides may still describe `search.list` as costing 100 units.
- List methods for videos, channels, playlists, playlistItems, subscriptions, and videoCategories cost 1 unit. `playlists.insert` and `playlistItems.insert` cost 50 units each.
- Every request, including invalid requests, costs at least 1 unit. Each additional page of a paginated call costs the call's full cost again, and the daily quota resets at midnight Pacific Time.
- A 12-video playlist uses about 651 main-bucket units plus 2 search calls. Cost constants must be configurable because the quota model differs by source.
- The pre-flight budget check must cover both buckets (`AUTH-6`), and `get_quota_status` must report both buckets (`AUTH-5`). The team's GCP project must confirm which model applies; this remains a TBD for Appendix C.

## What worked
- Checking the official pages showed that the quota model changed in June 2026, which the project brief does not reflect.
- Turning the plan into steps.

## What failed
- The AI could not open the shared work-plan document (access denied), so its text had to be pasted.
- Early advice was wrong twice and was corrected. It put research notes in inbox/, which the updated schema does not allow, and it said 20 FR requirements would do, while the Stage 1 definition of done asks for 30.
- The research notes were drafted from pages the AI fetched itself, not from pasted text as the brain-ingest skill requires. The dates and numbers were then checked against the pages by the author.

## Review
The author read and edited each draft before committing it.

## Links
- Related notes: [[srs-conventions]], [[youtube-api-missing-endpoints]], [[youtube-quota-costs]]
- Issues / PRs: #8
