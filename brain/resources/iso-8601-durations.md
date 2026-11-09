---
title: ISO 8601 Durations in the YouTube Data API
type: resource-note
author: Sricharan Anand
status: reviewed
created: 2026-11-09
source: "https://developers.google.com/youtube/data/reference/rest/v3/videos"
requirements: [FR-4.4, FR-5.2, FR-5.4, FR-5.9]
---

# ISO 8601 Durations in the YouTube Data API

## Summary
The YouTube API reports the length of a video in the `contentDetails.duration` property as an ISO 8601 duration string, such as PT15M33S. Our playlist rules about total time and maximum video length depend on turning these strings into seconds correctly. A video under an hour uses minutes and seconds, a longer one adds hours, and one of a day or more adds a day part. Live broadcasts and some unusual videos need special handling, because they can report a zero length or a non-standard form. Shorts cannot be told apart reliably: YouTube classifies them by shape and length (up to 3 minutes), and the API has no field for it.

## Key points
- **Format.** Under one hour, the value looks like `PT#M#S` (PT15M33S is 15 minutes 33 seconds). From one hour, it looks like `PT#H#M#S`. From one day, it looks like `P#DT#H#M#S` (official reference).
- **Parts can be missing.** A zero part is left out, so PT1H has no minutes or seconds and PT30S has no minutes.
- **Non-standard values exist.** A third-party library reports real responses such as `PT2S` (no minutes) and `P1W2DT6H21M32S` (a weeks part). A parser should accept a weeks part and read a week as 7 days.
- **Zero length.** The course checklist expects live streams to report `P0D`. I did not find this in the official reference, so test it with a real live video. The property `snippet.liveBroadcastContent` says whether a video is an upcoming or active broadcast.
- **Shorts.** Square or vertical videos of up to 3 minutes uploaded on or after 15 Oct 2024 are classified as Shorts (the earlier limit was 60 seconds). A third-party source reports that the API has no Shorts field, so a short duration is only a hint.
- **Worked values for tests:** PT4M59S = 299 s, PT5M = 300 s, PT19M59S = 1,199 s, PT1H = 3,600 s, PT1H2M10S = 3,730 s, P1DT1H = 90,000 s.

## How this applies to our project
- **FR-5.2 (total within 5%):** do all arithmetic in whole seconds. A request for 120 minutes (7,200 s) accepts totals from 6,840 s to 7,560 s.
- **FR-5.9 (maximum video length):** compare seconds with seconds. With a 20-minute limit, 1,200 s (20:00) is allowed and 1,201 s (20:01) is not.
- **FR-5.4 (preview):** add up seconds first and format afterwards, so the stated total always equals the sum of the listed durations.
- **FR-4.4 (histogram):** the 5 buckets in seconds are under 300, 300 to 599, 600 to 1,199, 1,200 to 3,599, and 3,600 or more. A zero-length duration (`P0D` or `PT0S`) is left out of every bucket and counted as excluded.
- **Unit tests (TQ-1):** cover PT4M59S, PT5M, PT19M59S, PT1H, PT1H2M10S, P1DT1H, PT30S, P0D, and a malformed string such as "15:33", which must be rejected.
- No requirement excludes Shorts from playlists. Add one only if the team decides it is needed.

## Links
- Related notes: [[youtube-quota-costs]], [[youtube-api-missing-endpoints]], [[srs-conventions]]
- Issues / PRs: #14
- Other sources (third-party, weaker than the official reference): the Fullscreen `yt` library's duration parser comments (https://codeclimate.com/github/Fullscreen/yt/lib/yt/models/content_detail.rb/source), the Shorts length change reported on Android Authority (https://www.androidauthority.com/youtube-shorts-longer-time-limit-3487658) and a note that there is no Shorts field in the API (https://singhamandeep.com/youtube-shorts-api/)
