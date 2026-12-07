# ADR-0009: preview_playlist accepts optional candidate_video_ids

- Status: Accepted
- Date: 2026-11-26
- Deciders: Sricharan Anand, Thapan K
- Closes: TBD-13
- Requirements: FR-5.1, FR-5.10, AUTH-7, SK-2.1, IF-SW-1.5, SEC-4
- Sources: [[youtube-quota-costs]], [[prompt-injection-and-confirmation]]

## Context
The video-to-playlist skill finds similar videos with find_similar_videos
(FR-1) and then needs preview_playlist (FR-5) to build a playlist from them.
Today preview_playlist builds its own candidate pool with up to 3 search.list
calls. Searching again would duplicate FR-1's work, spend search quota
(100/day shared by the team, C-2), and could return different videos than the
ones the user just saw. The tool set must stay at exactly 7 tools (IF-SW-1).

## Decision
preview_playlist gets one optional input, candidate_video_ids (1 to 50 IDs).

1. topic stays required (FR-5.1). With IDs it is the relevance reference for
   the solver and the default playlist title; it is not a search query.
2. When IDs are given, the tool makes 0 search.list calls and never falls back
   to searching. If the filtered pool cannot reach the target duration, the
   existing FR-5.6 fallback applies: closest proposal plus its shortfall; if
   0 videos qualify, "0 videos qualified" and no proposal.
3. Every ID must be a bare 11-character video ID (^[A-Za-z0-9_-]{11}$); URLs
   are not accepted in this field. The list is limited to 50 IDs as sent,
   before duplicates are removed (the input schema enforces maxItems 50,
   IF-SW-2). Any malformed ID, an empty list or more than 50 IDs rejects the
   whole request with INVALID_INPUT and 0 API calls (SEC-2). Duplicates are
   then removed, keeping first-seen order.
4. The IDs may not come from find_similar_videos, so the FR-1.5 exclusions
   apply on this path too. After the one videos.list call, any video that is
   not public, is age-restricted, is live or upcoming, or was not returned
   (deleted) is dropped and counted as excluded, before the FR-5.9 rules
   (maximum length, language) are applied.
5. The quota estimate for this path is 0 searches and 1 unit (one videos.list
   call for up to 50 IDs), so it still works when the search bucket is used up
   (AUTH-7).
6. The confirmation token binds to the videos the preview actually returned,
   not to the IDs the client sent, so SEC-4 is unchanged.

## Consequences
- Good: the skill's playlist comes from exactly the videos the user saw; 0
  search quota; tool count stays 7.
- Cost: the SRS needs a v1.1 edit (IF-SW-1.5, FR-5.1, FR-5.10, AUTH-7, SK-2.1,
  Table 3.3-A, Appendix C).
- Risk: client-supplied IDs are untrusted input; mitigated by strict validation, server-side FR-1.5 exclusions and FR-5.9 filtering, and the server-minted token.
- video-to-playlist should call find_similar_videos with limit 50 (no extra quota: ranking already covers the whole pool) so long playlists have enough candidates (SK-2.1)

## Alternatives considered
- Always search inside preview_playlist: wastes searches, can show different
  videos than FR-1 did.
- Add an 8th tool: breaks IF-SW-1.
- Accept IDs on create_playlist: violates IF-SW-4 (the tool never accepts a
  video list).
