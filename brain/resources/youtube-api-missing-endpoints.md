---
title: YouTube Data API - Missing Endpoints
type: resource-note
author: Sricharan Anand
status: reviewed
created: 2026-11-08
source: "https://developers.google.com/youtube/data/reference/rest"
requirements: [FR-1.2, FR-1.3, FR-2.3, FR-3.5, FR-4.3]
---

# YouTube Data API - Missing Endpoints

## Summary
The YouTube Data API v3 does not expose several signals that a recommender would normally use. This note lists what is missing, what approximations we can make, and what that means for the SRS requirements.

## Key points

### Not available through the API
- **Watch history:** YouTube does not expose the authenticated user's watch history through the Data API.
- **Like timestamps:** `videos.list` with `myRating=like` returns the videos a user has liked but not the date or time of each like.
- **Exact subscriber counts:** `channels.list` returns subscriber counts rounded to three significant figures once the channel reaches 1,000 subscribers.
- **Full view-count history:** the API returns the current total view count, not a time series.
- **Dislike counts:** YouTube removed public dislike counts in November 2021. The field still exists in the response schema but is always zero or absent.

### Approximations we use
- **Like date (unconfirmed, TBD-7, spike S3 #28):** retrieving the user's liked-videos playlist with `playlistItems.list` and reading each item's `snippet.publishedAt` is believed to give the date the video was added to that playlist. This is not confirmed as the exact timestamp of the Like action. Spike S3 (#28) must verify with a real test call before FR-4.3 relies on it.
- **Subscriber band:** rather than exact counts, we use a subscriber band for channel similarity (FR-2).

## How this applies to our project
- This is the rationale for computing similarity ourselves (FR-1, FR-2) and for building recommendations only from likes, subscriptions and playlists (FR-3).
- FR-4 can analyse those three sources only. Watch history belongs in the out-of-scope list in SRS 1.4.
- FR-4.3 is expected to use `playlistItems.list` on the user's liked-videos playlist, whose `snippet.publishedAt` is believed to be the date each video was added to that list, not necessarily the moment of the like. **Unconfirmed (TBD-7, spike S3 #28):** confirm with a test call before relying on it. This is distinct from watch history, which remains inaccessible.
- FR-2 should use a subscriber band, not exact counts.
- Period comparisons in FR-4 must not treat view counts from before and after the counting changes as equivalent.
- The similarity score must still work when tags are missing, using title and description alone.

## Links
- Related notes: [[srs-conventions]], [[youtube-quota-costs]]
- Issues / PRs: #8, #21
