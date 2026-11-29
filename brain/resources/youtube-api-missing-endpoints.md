---
title: YouTube Data API - Missing Endpoints
type: resource-note
author: Sricharan Anand
status: reviewed
created: 2026-11-08
source: "https://developers.google.com/youtube/data/revision_history"
requirements: [FR-1, FR-2, FR-3, FR-4, FR-4.3]
---

# YouTube Data API - Missing Endpoints

## Summary
The YouTube Data API v3 does not offer the signals a recommender would normally rely on. A user's watch history and Watch Later list cannot be read, the related-videos option of search has been switched off, and there is no way to ask for related channels. Some fields we might want are also private or coarse. Because of this, every similarity and recommendation feature in the product has to be built from metadata that we fetch and score ourselves.

## Key points
- **No Watch History.** Since September 2016 the watch-history and watch-later playlist IDs are fixed placeholder values (`HL`, `WL`) and listing them returns nothing. The docs state that these lists are not accessible (entries of 15 Sep 2016, 9 Sep 2020 and 28 Jan 2021).
- **No Related Videos.** The `relatedToVideoId` parameter of the `search.list` method was announced as deprecated on 12 Jun 2023 and stopped working on 7 Aug 2023.
- **No Related Channels.** No method returns them, and the channel properties for featured channels and related-channel display were deprecated on 12 May 2021.
- **Dislike Counts are Private.** Only the video owner receives them since Dec 2021.
- **Subscriber Counts are Coarse.** They are rounded down to three significant figures above 1,000 (Sep 2019).
- **View Counts Change Meaning.** Shorts counting changed on 31 Mar 2025, and public view counting was aligned across formats in Aug 2026.
- **Tags can be Absent.** The brief lists "missing tags" as a negative test.
- **Like date (unconfirmed, TBD-7, spike S3 #28):** retrieving the user's liked-videos playlist with `playlistItems.list` and reading each item's `snippet.publishedAt` is believed to give the date the video was added to that playlist. This is not confirmed as the exact timestamp of the Like action. Spike S3 (#28) must verify with a real test call before FR-4.3 relies on it.

## How this applies to our project
- This is the rationale for computing similarity ourselves (FR-1, FR-2) and for building recommendations only from likes, subscriptions and playlists (FR-3).
- FR-4 can analyse those three sources only. Watch history belongs in the out-of-scope list in SRS 1.4.
- FR-2 should use a subscriber band, not exact counts.
- Period comparisons in FR-4 must not treat view counts from before and after the counting changes as equivalent.
- The similarity score must still work when tags are missing, using title and description alone.
- FR-4.3 is expected to use `playlistItems.list` on the user's liked-videos playlist, whose `snippet.publishedAt` is believed to be the date each video was added to that list, not necessarily the moment of the like. **Unconfirmed (TBD-7, spike S3 #28):** confirm with a test call before relying on it. This is distinct from watch history, which remains inaccessible.

## Links
- Related notes: [[srs-conventions]], [[youtube-quota-costs]]
- Issues / PRs: #8, #21
