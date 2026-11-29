# ADR-0003: Playlist selection by exact dynamic programming, not greedy

- Status: Accepted
- Date: 2026-11-27
- Deciders: Sricharan Anand, reviewed by Thapan K
- Requirements: FR-5.2, FR-5.6, FR-5.9
- Sources: [[iso-8601-durations]]

## Context
FR-5.2 needs a proposal whose total duration is within 5% of the requested
total, built from whole videos that already pass the per-video constraints
(maximum length, language: FR-5.9). FR-5.6 needs the closest proposal and its
shortfall when no proposal fits the window. Results must be deterministic
(FR-5.2 AC-3). This is a 0/1 knapsack with a window constraint.

## Decision
1. Choose the subset of qualifying videos that maximises total relevance
   subject to 0.95 T <= total <= 1.05 T, using exact DP over total seconds:
   best[s] is the highest relevance reachable with total exactly s, with
   parent pointers for reconstruction. Granularity is 1 second. Cost is O(n x T), about 1 million steps for 150 videos and 2 hours. In pure Python this measured 0.03 s for that case and 0.16 s for 150 videos at a 10-hour target.
2. Among reachable totals in the window, pick the one with the highest
   relevance. Ties: closer to T, then fewer videos (each insert costs 50
   quota units), then the lexicographically smallest ID list.
3. If no total lies in the window, pick the reachable total closest to T
   (ties prefer under target) and report the shortfall in minutes (FR-5.6).
   If 0 videos qualify, return no proposal and say "0 videos qualified". A closer total above the window is searched only up to twice the target, because any total up to the target is already closer than that. If every video is longer than twice the target, the shortest video is returned.
4. Playlist order is relevance descending, ties by video ID. Relevance is the
   TF-IDF cosine of the video to the topic string (see ADR-0002).

## Why not greedy
Greedy by relevance can get stuck. For T = 120 minutes the window is 114 to
126. Take videos of 70, 60 and 58 minutes, with the 70-minute one most
relevant. Greedy takes 70, then 70 + 60 = 130 and 70 + 58 = 128 both overshoot,
so it ends at 70 minutes. DP finds 60 + 58 = 118. This example is a unit test.

## Consequences
- Good: exact within the window; deterministic; explainable.
- Cost: a table of about T entries per request and one row of choices per video. Pure Python, no numpy; if the performance tests show a problem, vectorising stays confined to the solver.
- Property tests: every chosen video passes the per-video constraints; if any
  subset lies in the window the result lies in it; relevance is never below
  greedy's; the same input gives the same output; the preview total equals
  the sum of the item durations.

## Alternatives considered
- Greedy by relevance: fails the example above.
- Brute force or meet-in-the-middle: exponential in the number of candidates.
- An ILP solver: an extra heavy dependency for a problem this small.
