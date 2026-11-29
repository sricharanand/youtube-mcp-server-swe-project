"""Playlist solver: pick whole videos that fit a target length (FR-5.2, FR-5.6, FR-5.9).

Exact 0/1 knapsack over whole seconds, not greedy (ADR-0003). Pure functions, no I/O.
The caller (the preview service, #49) computes each video's relevance to the topic.

Choice rules, in order:
1. A total inside the +/-5% window beats any total outside it (FR-5.2).
2. Inside the window: highest total relevance; then closest to the target; then fewer
   videos (each insert costs 50 quota units); then the earlier total; then the
   lexicographically smallest list of video IDs.
3. With nothing in the window: the reachable total closest to the target, preferring
   under the target on a tie; then the same relevance / fewer videos / smallest IDs rules
   (FR-5.6).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from ytintel.domain.models import PlaylistConstraints, Proposal, Video, VideoId

TOLERANCE_PERCENT = 5  # FR-5.2
MAX_CANDIDATES = 1000  # the service passes at most about 150

_RELEVANCE_SCALE = 1_000_000  # relevance becomes an integer, so ties are exact
# A table value packs (relevance, fewer videos) into one integer: relevance * _BASE plus
# (_BASE - 1 - video count). Higher is better, and every comparison is exact.
_BASE = 1 << 12


@dataclass(frozen=True, slots=True)
class Candidate:
    video: Video
    relevance: float  # 0.0 to 1.0, topic relevance computed by the caller


def language_matches(video_language: str | None, wanted: str) -> bool:
    """Compare primary language subtags: en-US matches en. Unknown language never matches."""
    if not video_language:
        return False

    def primary(tag: str) -> str:
        return tag.strip().lower().replace("_", "-").split("-")[0]

    return primary(video_language) == primary(wanted)


def _unusable(video: Video) -> bool:
    """The FR-1.5 rules. They apply here too, because candidate IDs may come from anywhere
    (ADR-0009)."""
    return (
        not video.is_public
        or video.age_restricted
        or video.live_status != "none"
        or video.duration_seconds <= 0
    )


def _qualifying(
    candidates: Sequence[Candidate], constraints: PlaylistConstraints
) -> tuple[list[tuple[Video, int]], int]:
    """Apply FR-1.5 and FR-5.9. Returns (video, integer relevance) pairs and the number of
    candidates dropped. Duplicate IDs are ignored, not counted."""
    max_seconds = constraints.max_video_minutes * 60
    seen: set[VideoId] = set()
    kept: list[tuple[Video, int]] = []
    excluded = 0
    for candidate in candidates:
        video = candidate.video
        if video.id in seen:
            continue
        seen.add(video.id)
        if (
            _unusable(video)
            or video.duration_seconds > max_seconds
            or not language_matches(video.language, constraints.language)
        ):
            excluded += 1
            continue
        relevance = round(min(1.0, max(0.0, candidate.relevance)) * _RELEVANCE_SCALE)
        kept.append((video, relevance))
    return kept, excluded


def _knapsack(
    durations: Sequence[int], relevances: Sequence[int], size: int
) -> tuple[list[int], list[bytearray]]:
    """best[s] is the best packed value for a subset totalling exactly s seconds, or -1 if
    no subset does. taken[i][s] records whether item i was taken for total s, so the subset
    can be rebuilt. On a tie the item is taken, so items processed last are preferred."""
    best = [-1] * (size + 1)
    best[0] = _BASE - 1  # the empty set: relevance 0, 0 videos
    taken: list[bytearray] = []
    for duration, relevance in zip(durations, relevances, strict=True):
        row = bytearray(size + 1)
        gain = relevance * _BASE - 1  # more relevance, one more video
        for s in range(size, duration - 1, -1):
            before = best[s - duration]
            if before >= 0 and before + gain >= best[s]:
                best[s] = before + gain
                row[s] = 1
        taken.append(row)
    return best, taken


def _rebuild(taken: Sequence[bytearray], durations: Sequence[int], total: int) -> list[int]:
    chosen: list[int] = []
    for i in range(len(taken) - 1, -1, -1):
        if taken[i][total]:
            chosen.append(i)
            total -= durations[i]
    return chosen


def solve(candidates: Sequence[Candidate], constraints: PlaylistConstraints) -> Proposal:
    """Propose a playlist for the constraints (FR-5.2, FR-5.6, FR-5.9).

    An empty `videos` tuple means no video qualified. `shortfall_seconds` is signed, as in
    the domain contract: 0 inside the window, otherwise `target_seconds - total_seconds`,
    positive when the proposal is short of the target and negative when it is over.
    """
    if constraints.total_minutes <= 0:
        raise ValueError("total_minutes must be greater than 0")
    if len(candidates) > MAX_CANDIDATES:
        raise ValueError(f"at most {MAX_CANDIDATES} candidates")

    target = constraints.total_minutes * 60
    low = -(-target * (100 - TOLERANCE_PERCENT) // 100)  # ceil
    high = target * (100 + TOLERANCE_PERCENT) // 100  # floor

    kept, excluded = _qualifying(candidates, constraints)
    if not kept:
        return Proposal(
            videos=(),
            total_seconds=0,
            target_seconds=target,
            within_tolerance=False,
            shortfall_seconds=target,
            excluded_count=excluded,
        )

    # Largest ID first, so that the smallest IDs are processed last and win ties.
    items = sorted(kept, key=lambda pair: pair[0].id, reverse=True)
    durations = [video.duration_seconds for video, _ in items]
    relevances = [relevance for _, relevance in items]
    total_length = sum(durations)

    size = min(high, total_length)
    best, taken = _knapsack(durations, relevances, size)

    def window_key(s: int) -> tuple[int, int, int, int]:
        relevance, fewer = divmod(best[s], _BASE)
        return (relevance, -abs(s - target), fewer, -s)

    in_window = [s for s in range(max(low, 1), size + 1) if best[s] >= 0]
    if in_window:
        chosen = _rebuild(taken, durations, max(in_window, key=window_key))
    else:
        # Nothing fits the window. A closer total above it can exist, but never beyond twice
        # the target, because any total up to the target is already closer than that.
        if total_length > high:
            size = min(2 * target, total_length)
            best, taken = _knapsack(durations, relevances, size)
        reachable = [s for s in range(1, size + 1) if best[s] >= 0]
        if reachable:

            def closest_key(s: int) -> tuple[int, int, int, int]:
                relevance, fewer = divmod(best[s], _BASE)
                return (-abs(s - target), -s, relevance, fewer)

            chosen = _rebuild(taken, durations, max(reachable, key=closest_key))
        else:
            # Every video is longer than twice the target: the shortest one is closest.
            shortest = min(
                range(len(items)),
                key=lambda i: (durations[i], -relevances[i], items[i][0].id),
            )
            chosen = [shortest]

    chosen_items = sorted(
        (items[i] for i in chosen), key=lambda pair: (-pair[1], pair[0].id)
    )  # playlist order: relevance descending, ties by video ID
    total = sum(video.duration_seconds for video, _ in chosen_items)
    within = low <= total <= high
    return Proposal(
        videos=tuple(video for video, _ in chosen_items),
        total_seconds=total,
        target_seconds=target,
        within_tolerance=within,
        shortfall_seconds=0 if within else target - total,
        excluded_count=excluded,
    )
