# ADR-0012: Channel candidate pool built from video search

- Status: Accepted
- Date: 2026-11-27
- Deciders: Sricharan Anand, reviewed by Thapan K
- Requirements: FR-2.2, FR-2.3, FR-2.5, PERF-2, C-2
- Sources: [[youtube-api-missing-endpoints]], [[youtube-quota-costs]]

## Context
The API has no related-channels endpoint, so candidates must come from a
search. search.list is limited to 100 calls per day for the whole team
(C-2) and FR-2.2 allows at most 3 per request. search.list with
type=channel returns channels without their videos. FR-2.3 needs category mix
and tags, which would cost extra calls for every candidate channel.

## Decision
1. Search for videos (at most 3 search.list calls, type=video) using the seed
   channel's keywords and the tags of its top videos, then group the results
   by channelId. These are the candidate channels.
2. One videos.list batch (up to 50 IDs, 1 unit) gives each candidate
   channel's sample videos, so tags and categories come for free.
3. One channels.list batch (up to 50 IDs, 1 unit) gives descriptions,
   keywords and subscriber counts.
4. The seed side uses channels.list (1 unit), its uploads playlist via
   playlistItems.list (1 unit, 50 items) and one videos.list call (1 unit).
5. Features, each in [0, 1], weighted one third each (FR-2.3): TF-IDF cosine
   over description, keywords and sample-video tags; cosine between category
   count vectors; subscriber band, with band = floor(log10(max(subs, 1))) and
   closeness = max(0, 1 - |band difference| / 3), 0.5 when the count is hidden.
   Subscriber counts are rounded and can be hidden, which is why bands are used.
6. The seed channel and every unavailable channel are excluded (FR-2.5).

## Consequences
- Good: about 3 searches and 6 units per request, matching the Table 3.3-A
  estimate; one videos.list batch serves every candidate.
- Cost: a candidate is any channel with a video matching the query, so a
  channel that rarely posts on this topic is missed, and its category mix
  reflects only the matching sample, not its whole catalogue.

## Alternatives considered
- search.list with type=channel, then fetch each channel's uploads and videos:
  at least 2 extra units for every candidate (up to 50), well over the 6-unit
  estimate, and it needs more search calls to get enough candidates.
  
