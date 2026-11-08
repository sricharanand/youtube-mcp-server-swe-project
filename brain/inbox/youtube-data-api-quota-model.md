---
title: YouTube Data API quota model
type: inbox-note
author: Person B
status: proposed
created: 2026-11-08
source: https://developers.google.com/youtube/v3/determine_quota_cost
requirements: [AUTH-5, AUTH-6, PERF-2, C-2]
---

# YouTube Data API quota model

## Summary
The YouTube Data API provides a default allocation of 10,000 units per project each day for general endpoints. List methods generally cost 1 unit, while selected insert methods cost more. Requests that are invalid still cost at least 1 unit, and each additional page costs the full method cost again. The daily quota resets at midnight Pacific Time. `search.list` and `videos.insert` are described here as separate 100-call buckets with 1 unit per call, but the project's Cloud Console Quotas page must confirm the applicable model.

## Key points
- The default allocation is 10,000 units per project per day for general endpoints.
- `search.list` and `videos.insert` have separate buckets of 100 calls per day, with 1 unit per call according to the source as fetched on 2026-11-08.
- List methods for videos, channels, playlists, playlistItems, subscriptions, and videoCategories cost 1 unit.
- `playlists.insert` and `playlistItems.insert` cost 50 units each.
- Every request, including invalid requests, costs at least 1 unit.
- Each additional page of a paginated call costs the call's full cost again.
- The daily quota resets at midnight Pacific Time.
- The course work plan and third-party guides may still describe `search.list` as costing 100 units; the project's Cloud Console Quotas page must be checked.

## How this applies to our project
- The pre-flight budget check must cover both quota buckets (`AUTH-6`).
- `get_quota_status` must report both buckets (`AUTH-5`).
- A 12-video playlist uses about 651 main-bucket units plus 2 search calls.
- Cost constants must be configurable because the quota model differs by source.
- The team's GCP project must confirm which model applies; this remains a TBD for Appendix C.

## Links
- Related notes: [[srs-conventions]]
- Issues / PRs: #
