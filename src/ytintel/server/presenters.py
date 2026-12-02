"""Turn service results into tool results (IF-UI-1, IF-UI-2, IF-UI-4).

Summaries use only numbers and our own words. YouTube text goes into `untrusted`, where
build_result() also checks that it never reaches the summary (SEC-5).
"""

from __future__ import annotations

from datetime import UTC

from mcp.types import CallToolResult

from ytintel.domain.channel_scoring import SimilarChannels
from ytintel.domain.models import CreatedPlaylist, Proposal, QuotaUsage
from ytintel.domain.recommender import InsufficientData, Recommendations
from ytintel.domain.video_scoring import SimilarVideos
from ytintel.server.envelope import (
    build_result,
    channel_url,
    format_duration,
    playlist_url,
    video_url,
)
from ytintel.server.outputs import (
    ChannelFeatureScores,
    CreatePlaylistOutput,
    FindSimilarChannelsOutput,
    FindSimilarVideosOutput,
    PreviewItem,
    PreviewPlaylistOutput,
    QuotaStatus,
    RecommendedVideo,
    RecommendVideosOutput,
    SeedChannel,
    SeedVideo,
    SimilarChannel,
    SimilarVideo,
    UntrustedChannelText,
    UntrustedRecommendationText,
    UntrustedVideoText,
    VideoFeatureScores,
)
from ytintel.services.playlist_preview import PreviewResult

# IF-UI-4 / FR-5.4: this exact text ends every preview. It is two sentences, so two parts.
NOTHING_CREATED = "Nothing has been created yet."
REPLY_TO_CONFIRM = "Reply to confirm, or change the request."


def _plural(count: int, word: str) -> str:
    return f"{count} {word}" if count == 1 else f"{count} {word}s"


def shortfall_minutes(proposal: Proposal) -> int:
    """Whole minutes, signed like shortfall_seconds (positive = short). Rounded away from
    zero, so a proposal outside the 5% window never reports 0 (FR-5.6)."""
    if proposal.within_tolerance or proposal.shortfall_seconds == 0:
        return 0
    minutes = -(-abs(proposal.shortfall_seconds) // 60)
    return minutes if proposal.shortfall_seconds > 0 else -minutes


def preview_result(result: PreviewResult) -> CallToolResult:
    proposal = result.proposal
    items = [
        PreviewItem(
            position=position,
            video_id=video.id,
            url=video_url(video.id),
            duration=format_duration(video.duration_seconds),
            untrusted=UntrustedVideoText(
                title=video.title.text, channel_title=video.channel_title.text
            ),
        )
        for position, video in enumerate(proposal.videos, start=1)
    ]
    # FR-5.4 AC-2: the stated total is the sum of the listed rows, by construction.
    total_seconds = sum(video.duration_seconds for video in proposal.videos)
    shortfall = shortfall_minutes(proposal)
    output = PreviewPlaylistOutput(
        items=items,
        total_duration=format_duration(total_seconds),
        requested_duration=format_duration(proposal.target_seconds),
        within_tolerance=proposal.within_tolerance,
        shortfall_minutes=shortfall,
        excluded_count=proposal.excluded_count,
        default_title=result.default_title,
        confirmation_token=result.token,
        expires_at=(
            result.expires_at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
            if result.expires_at
            else None
        ),
        created=False,
    )
    if result.token is None or not items:
        # FR-5.6: no qualifying video, so no proposal and nothing to confirm.
        summary = [
            "No video met the request, so there is no playlist to confirm.",
            "Nothing has been created.",
            "Try a broader topic, a longer maximum video length or another language.",
        ]
        return build_result(summary, output)

    headline = (
        f"Proposed playlist: {_plural(len(items), 'video')},"
        f" {format_duration(total_seconds)} in total"
        f" for the {format_duration(proposal.target_seconds)} requested"
    )
    if shortfall > 0:
        headline += f", {_plural(shortfall, 'minute')} short"
    elif shortfall < 0:
        headline += f", {_plural(-shortfall, 'minute')} over"
    return build_result([headline + ".", NOTHING_CREATED, REPLY_TO_CONFIRM], output)


def created_result(created: CreatedPlaylist, title: str) -> CallToolResult:
    """Step 9 of create_playlist (FR-5.5, SAFE-4). The title stays out of the summary:
    the AI client chose it, so it is not ours to repeat."""
    output = CreatePlaylistOutput(
        playlist_id=created.playlist_id,
        url=playlist_url(created.playlist_id),
        visibility="private",
        title=title,
        requested=created.requested,
        added=list(created.added),
        failed=list(created.failed),
    )
    added, requested = len(created.added), created.requested
    if not created.failed:
        summary = [
            f"Created a private playlist with {added} of {requested} videos.",
            "The link is in the result.",
        ]
    else:
        summary = [
            f"Created a private playlist, but only {added} of {requested} videos were added.",
            "Adding stopped at the first video that failed, which is named in the result.",
            "The link is in the result.",
        ]
    return build_result(summary, output)


# --------------------------------------------------------------------------- read tools


def _score(value: float) -> float:
    """IF-UI-2: scores show 2 decimals."""
    return round(value, 2)


def _excluded(count: int) -> str:
    if count == 0:
        return ""
    return f" {_plural(count, 'candidate')} left out as private, unavailable or unsuitable."


def similar_videos_result(result: SimilarVideos) -> CallToolResult:
    """FR-1.4, IF-UI-3: numbered from 1, with the overall and the 4 feature scores."""
    seed = result.seed
    if seed is None:  # the service always sets it; a missing seed is our bug, not the user's
        raise ValueError("find_similar_videos result has no seed")
    items = [
        SimilarVideo(
            rank=rank,
            video_id=ranked.video.id,
            url=video_url(ranked.video.id),
            duration=format_duration(ranked.video.duration_seconds),
            score=_score(ranked.score),
            features=VideoFeatureScores(
                text=_score(ranked.features.text),
                category=_score(ranked.features.category),
                duration=_score(ranked.features.duration),
                channel_overlap=_score(ranked.features.channel_overlap),
            ),
            untrusted=UntrustedVideoText(
                title=ranked.video.title.text, channel_title=ranked.video.channel_title.text
            ),
        )
        for rank, ranked in enumerate(result.ranked, start=1)
    ]
    output = FindSimilarVideosOutput(
        seed=SeedVideo(
            video_id=seed.id,
            url=video_url(seed.id),
            duration=format_duration(seed.duration_seconds),
            untrusted=UntrustedVideoText(
                title=seed.title.text, channel_title=seed.channel_title.text
            ),
        ),
        items=items,
    )
    if not items:
        summary = ["No similar videos were found." + _excluded(result.excluded_count)]
    else:
        summary = [
            f"Found {_plural(len(items), 'similar video')}, best first."
            + _excluded(result.excluded_count),
            "Scores are calculated by this server, not by YouTube.",
        ]
    return build_result(summary, output)


def similar_channels_result(result: SimilarChannels) -> CallToolResult:
    """FR-2.4, IF-UI-3: numbered from 1, with the overall and the 3 feature scores."""
    seed = result.seed
    if seed is None:
        raise ValueError("find_similar_channels result has no seed")
    items = [
        SimilarChannel(
            rank=rank,
            channel_id=ranked.channel.id,
            url=channel_url(ranked.channel.id),
            score=_score(ranked.score),
            features=ChannelFeatureScores(
                text=_score(ranked.features.text),
                category_mix=_score(ranked.features.category_mix),
                subscriber_band=_score(ranked.features.subscriber_band),
            ),
            untrusted=UntrustedChannelText(title=ranked.channel.title.text),
        )
        for rank, ranked in enumerate(result.ranked, start=1)
    ]
    output = FindSimilarChannelsOutput(
        seed=SeedChannel(
            channel_id=seed.id,
            url=channel_url(seed.id),
            untrusted=UntrustedChannelText(title=seed.title.text),
        ),
        items=items,
    )
    if not items:
        summary = ["No similar channels were found." + _excluded(result.excluded_count)]
    else:
        summary = [
            f"Found {_plural(len(items), 'similar channel')}, best first."
            + _excluded(result.excluded_count),
            "Scores are calculated by this server, not by YouTube.",
        ]
    return build_result(summary, output)


def recommendations_result(result: Recommendations | InsufficientData) -> CallToolResult:
    """FR-3.4 and FR-3.6. Below 10 activity items this is a notice, not an error."""
    if isinstance(result, InsufficientData):
        output = RecommendVideosOutput(activity_count=result.count, needs_topic=True, items=[])
        summary = [
            f"Only {_plural(result.count, 'activity item')} found in your likes,"
            " playlists and subscriptions, which is too few to recommend from.",
            "Ask the user for a topic instead.",
        ]
        return build_result(summary, output)

    items = [
        RecommendedVideo(
            rank=rank,
            video_id=ranked.video.id,
            url=video_url(ranked.video.id),
            duration=format_duration(ranked.video.duration_seconds),
            score=_score(ranked.score),
            # Numbers and our own words only: the terms themselves are YouTube text.
            reason=(
                f"Shares {_plural(len(ranked.matched_terms), 'term')} with your {ranked.source}."
            ),
            untrusted=UntrustedRecommendationText(
                title=ranked.video.title.text,
                channel_title=ranked.video.channel_title.text,
                matched_terms=[term.text for term in ranked.matched_terms],
            ),
        )
        for rank, ranked in enumerate(result.ranked, start=1)
    ]
    output = RecommendVideosOutput(
        activity_count=result.activity_count, needs_topic=False, items=items
    )
    summary = [
        f"Recommended {_plural(len(items), 'video')}, best first."
        + _excluded(result.excluded_count),
        "Scores are calculated by this server, not by YouTube.",
    ]
    return build_result(summary, output)


def quota_result(usage: QuotaUsage) -> CallToolResult:
    """AUTH-6: local numbers only."""
    output = QuotaStatus(
        searches_used=usage.searches_used,
        searches_remaining=usage.searches_remaining,
        units_used=usage.units_used,
        units_remaining=usage.units_remaining,
        resets_at=usage.resets_at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    )
    summary = [
        f"{_plural(usage.searches_used, 'search')} and {_plural(usage.units_used, 'unit')}"
        " used today.",
        f"{usage.searches_remaining} searches and {usage.units_remaining} units remain.",
    ]
    return build_result(summary, output)
