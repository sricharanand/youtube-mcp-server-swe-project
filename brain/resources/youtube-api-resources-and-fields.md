---
title: YouTube Data API - Resources, Fields and Errors
type: resource-note
author: Sricharan Anand
status: reviewed
created: 2026-11-09
source: "https://developers.google.com/youtube/data/reference/rest/v3/videos"
requirements: [FR-1.1, FR-1.5, FR-1.6, FR-2.1, FR-2.5, FR-2.6, FR-3.1, FR-3.5, FR-4.1, FR-4.2, FR-4.3, FR-4.5, FR-4.6, FR-5.1, FR-5.5, FR-5.7, FR-5.9]
---

# YouTube Data API - Resources, Fields and Errors

## Summary
This note lists the YouTube Data API resources, parameters, and fields that our features rely on, and the limits that affect them. Videos are read by ID, or as the user's liked videos with the `myRating` option, and each call costs 1 unit. Channels can be found by ID or by handle. Playlists are created with `playlists.insert` (50 units) and filled with `playlistItems.insert` (50 units each). Dates for the monthly trend come from the date an item was added to a playlist or a subscription was created. A user with a Google account but no YouTube channel gets a 401 error, `youtubeSignupRequired`. Several details still need one test call on a real account. They are listed at the end.

## Key points

### Videos (`videos.list`, 1 unit per call)
- **Lookup:** by `id` (a comma-separated list of video IDs), or the authorised user's liked videos with `myRating=like` (authorised requests only).
- **Fields we use:** `snippet.title`, `snippet.description`, `snippet.tags[]` (optional), `snippet.categoryId`, `snippet.channelId`, `snippet.defaultLanguage` (language of the title and description), `snippet.defaultAudioLanguage` (language of the default audio track), `snippet.liveBroadcastContent`, `contentDetails.duration` (see [[iso-8601-durations]]), and `status.privacyStatus`.
- **Age restriction:** the resource has `contentDetails.contentRating`, which includes a `ytRating` value. Confirm which value marks an age-restricted video.
- **IDs and URLs:** a video ID is a plain string; our brief fixes it at 11 characters. Common URL forms are the watch URL with `v=`, `youtu.be/ID`, and `/shorts/ID`. The API does not parse URLs, so our parser must (FR-1.1).

### Channels (`channels.list`, 1 unit per call)
- **Lookup:** by `id`, by `forHandle` (with or without the @), or `mine` for the authorised user's own channel. `forUsername` covers older usernames. I found no parameter for custom `/c/` URLs, so treat them as unsupported until a test shows otherwise.
- **Related playlists:** `contentDetails.relatedPlaylists.uploads` is the playlist of the channel's uploads, and `.likes` is the playlist of its liked videos. `.favorites` is deprecated.
- **IDs:** a third-party example shows channel IDs starting with `UC`.
- **Subscriber counts** are rounded (see [[youtube-api-missing-endpoints]]).

### Dates for trends
- **Playlist items:** `snippet.publishedAt` is the date the item was added to the playlist. This applies to ordinary playlist items and items in the user's liked-videos playlist.
- **Subscriptions:** `snippet.publishedAt` is the date the subscription was created.
- **Likes:** `videos.list` with `myRating=like` returns liked videos but does not provide their like date. To obtain the activity date, retrieve the user's liked-videos playlist with `playlistItems.list` and use each item's `snippet.publishedAt`. This is the date added to the playlist; do not describe it as a guaranteed exact timestamp of the Like action.
<<<<<<< HEAD
- **Unconfirmed (TBD-7, spike S3 #28):** playlistItems.list on the liked-videos playlist returns snippet.publishedAt, which is believed to be the date the video was added to that playlist, not necessarily the time of the like. Confirm with a test call before relying on it.
=======
>>>>>>> e38bb110f13b001b2816d9cbb8b80fe44b87e19e

### Playlists
- **`playlists.insert`** costs 50 units and needs OAuth 2.0. The body must have `snippet.title`. `status.privacyStatus` can be `public`, `unlisted`, or `private`, and the official example creates a private playlist. A client library generated from Google's API description lists `youtube` and `youtube.force-ssl` as accepted scopes. Confirm this in the Authorization section of the reference.
- **`playlistItems.insert`** costs 50 units (see [[youtube-quota-costs]]). The body needs `snippet.playlistId` and `snippet.resourceId` with the video ID.
- **Errors specific to `playlists.insert`:** `maxPlaylistExceeded` (400), `playlistForbidden` (403), `invalidPlaylistSnippet` (400), and `playlistTitleRequired` (400).

### Common errors
- `youtubeSignupRequired` (401): the user has a Google account but no YouTube channel. Such a user can use some authorised features but needs a channel for others, such as uploading.
- `authenticatedUserNotChannel` (403): the authenticated user must resolve to a channel but does not.
- `quotaExceeded` (403), `insufficientPermissions` (403, token scopes too narrow), and `authorizationRequired` (401, `mine` used without authorisation).

### Not yet verified (one test pass on a team member's own account; do not save the output)
- That the likes playlist can be read with `playlistItems.list` and shows the date.
- What `videos.list` returns for a private or deleted ID (expected: no item).
- That videos added one by one appear in the order added.
- The `ytRating` value for age-restricted videos.
- The current `topicDetails` fields (the brief lists them).
- The parameters of `videoCategories.list` (category names for FR-4.2) and of `subscriptions.list` with `mine`.
- The maximum number of IDs per `videos.list` call.

## How this applies to our project
- **FR-1.1, FR-1.6, FR-2.1, FR-2.6:** our parser handles the video and channel formats above, and the error message names the accepted formats.
- **FR-1.5, FR-2.5:** exclusions rely on `status.privacyStatus`, the content rating and missing results.
- **FR-3.1, FR-3.5, FR-4.x:** liked videos, subscriptions, and playlists are read with a read-only scope. The dates for FR-4.3 come from the fields above.
- **FR-5.5:** the playlist is created with `privacyStatus` set to `private`.
- **FR-5.7:** map `youtubeSignupRequired` to the "a YouTube channel is required" message and ask B whether `authenticatedUserNotChannel` should map to it as well.
- **FR-5.9:** treat `defaultAudioLanguage` as the video's language. A video without it counts as having no language metadata.

## Links
- Related notes: [[youtube-quota-costs]], [[youtube-api-missing-endpoints]], [[iso-8601-durations]], [[srs-conventions]]
<<<<<<< HEAD
- Issues / PRs: #14, #21
- Other official sources: channels (https://developers.google.com/youtube/data/reference/rest/v3/channels), videos.list (https://developers.google.com/youtube/data/reference/rest/v3/videos/list), playlists.insert (https://developers.google.com/youtube/data/reference/rest/v3/playlists/insert), playlistItems (https://developers.google.com/youtube/data/reference/rest/v3/playlistItems), subscriptions (https://developers.google.com/youtube/data/reference/rest/v3/subscriptions), and errors (https://developers.google.com/youtube/data/reference/rest/v3/errors)
- Third-party, weaker: the accepted-scopes listing in a generated client library (https://github.com/timothypratley/happygapi/blob/c713e0a9fd36cf4cba1ddfd70681933018c75c3c/src/happygapi/youtube/playlists.clj)
