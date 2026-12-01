---
title: YouTube Data API - Quota Costs
type: resource-note
author: Sricharan Anand
status: reviewed
created: 2026-11-08
source: "https://developers.google.com/youtube/data/determine_quota_cost"
requirements: [C-2]
---

# YouTube Data API - Quota Costs

## Summary
In June 2026 YouTube split the Data API quota into separate buckets. By default a project can make 100 `search.list` calls, 100 `videos.insert` calls per day, each costing one unit from its own bucket, and 10,000 units per day combined for all other endpoints. Most reads cost 1 unit, while creating a playlist or adding an item to one costs 50. Older articles and the project brief describe the previous model, in which one search cost 100 units out of 10,000, so their numbers are out of date.

## Key points
- **Separate Buckets since 1 Jun 2026** (revision history). The quota cost page lists the defaults: 100 `search.list` calls per day, 100 `videos.insert` calls per day, and 10,000 units per day combined for all other methods.
- **Reads Cost 1 Unit:** `videos.list`, `channels.list`, `playlistItems.list`, `playlists.list`, `subscriptions.list`, `videoCategories.list`.
- **The Writes we need Cost 50 units each:** `playlists.insert` and `playlistItems.insert`.
- **Every Request costs at least 1 unit,** even an invalid one.
- **Worked Example:** a 30-video playlist costs 50 + 30 x 50 = 1,550 units at Google's prices, so about 6 fit in 10,000 units. Our own workflow adds the 1-unit `channels.list mine=true` check of FR-5.7 before the first write, so `cost_model.py` prices it as 1 + 50 + 50n: 1,551 for 30 videos, 451 for 8 (team decision, 2026-11-27).
- **These are Defaults.** Our project's real allocation has to be checked in the Google Cloud Console.

## How this applies to our project
- SRS constraint C-2 was written from the brief's "10,000 units per day". B has to decide whether to restate it per bucket.
- The 100 searches per day are shared by all users and all test runs of the project. FR-1.2 and FR-2 should use few `search.list` calls per request and cache results.
- Cheaper ways to build candidate pools are a channel's uploads through `playlistItems.list` and batched `videos.list` lookups (check the reference for the maximum IDs per call).
- The pre-flight budget check (TQ-6) must price a playlist creation, for example the 1,551-unit case, before the first write call.
- Open questions for Appendix C: our actual quotas (owner B), and the maximum number of searches per request (owner A with B).

## Links
- Related notes: [[srs-conventions]], [[youtube-api-missing-endpoints]]
- Issues / PRs: #8, #21
