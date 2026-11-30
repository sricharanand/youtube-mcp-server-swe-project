"""Turn service results into tool results (IF-UI-1, IF-UI-2, IF-UI-4).

Summaries use only numbers and our own words. YouTube text goes into `untrusted`, where
build_result() also checks that it never reaches the summary (SEC-5).
"""

from __future__ import annotations

from datetime import UTC

from mcp.types import CallToolResult

from ytintel.domain.models import CreatedPlaylist, Proposal
from ytintel.server.envelope import build_result, format_duration, playlist_url, video_url
from ytintel.server.outputs import (
    CreatePlaylistOutput,
    PreviewItem,
    PreviewPlaylistOutput,
    UntrustedVideoText,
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
