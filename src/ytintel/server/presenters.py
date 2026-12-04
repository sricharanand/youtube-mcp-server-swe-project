"""Turn service results into tool results (IF-UI-1, IF-UI-2, IF-UI-4).

Summaries use only numbers and our own words. YouTube text goes into `untrusted`, where
build_result() also checks that it never reaches the summary (SEC-5). Summary parts are
sentence() templates, so a title that happens to match our fixed wording ("Similar
Videos") cannot fail the check: only the values put into the wording are compared.
"""

from __future__ import annotations

from datetime import UTC
from typing import cast

from mcp.types import CallToolResult

from ytintel.domain.channel_scoring import SimilarChannels
from ytintel.domain.models import (
    CreatedPlaylist,
    EngagementMetrics,
    EngagementReport,
    Proposal,
    QuotaUsage,
)
from ytintel.domain.recommender import InsufficientData, Recommendations
from ytintel.domain.video_scoring import SimilarVideos
from ytintel.server.envelope import (
    SummaryPart,
    build_result,
    channel_url,
    format_date,
    format_duration,
    playlist_url,
    sentence,
    video_url,
)
from ytintel.server.outputs import (
    AnalyseEngagementOutput,
    CategoryCountOut,
    ChannelCountOut,
    ChannelFeatureScores,
    CreatePlaylistOutput,
    EngagementMetricsOut,
    FindSimilarChannelsOutput,
    FindSimilarVideosOutput,
    MonthCountOut,
    PeriodOut,
    PreviewItem,
    PreviewPlaylistOutput,
    QuotaStatus,
    ReadLimit,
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
NOTHING_CREATED = sentence("Nothing has been created yet.")
REPLY_TO_CONFIRM = sentence("Reply to confirm, or change the request.")
SERVER_SCORES = sentence("Scores are calculated by this server, not by YouTube.")


def _noun(count: int, word: str, plural: str | None = None) -> str:
    """'video' or 'videos'; pass ``plural`` for words that don't just add "s"."""
    return word if count == 1 else plural or word + "s"


def _plural(count: int, word: str, plural: str | None = None) -> str:
    """'1 video', '3 videos'. For text outside summaries; summaries use _count()."""
    return f"{count} {_noun(count, word, plural)}"


def _count(count: int, word: str, plural: str | None = None) -> str:
    """A template fragment such as "{} videos". The noun is our wording and only the
    number is a value, so a title such as "Similar Videos" cannot match it (SEC-5)."""
    return "{} " + _noun(count, word, plural)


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
        nothing = [
            sentence("No video met the request, so there is no playlist to confirm."),
            sentence("Nothing has been created."),
            sentence("Try a broader topic, a longer maximum video length or another language."),
        ]
        return build_result(nothing, output)

    values: list[object] = [
        len(items),
        format_duration(total_seconds),
        format_duration(proposal.target_seconds),
    ]
    template = "Proposed playlist: " + _count(len(items), "video")
    template += ", {} in total for the {} requested"
    if shortfall > 0:
        template += ", " + _count(shortfall, "minute") + " short"
        values.append(shortfall)
    elif shortfall < 0:
        template += ", " + _count(-shortfall, "minute") + " over"
        values.append(-shortfall)
    headline = sentence(template + ".", *values)
    return build_result([headline, NOTHING_CREATED, REPLY_TO_CONFIRM], output)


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
    link = sentence("The link is in the result.")
    summary: list[SummaryPart]
    if not created.failed:
        summary = [
            sentence("Created a private playlist with {} of {} videos.", added, requested),
            link,
        ]
    else:
        summary = [
            sentence(
                "Created a private playlist, but only {} of {} videos were added.",
                added,
                requested,
            ),
            sentence(
                "Adding stopped at the first video that failed, which is named in the result."
            ),
            link,
        ]
    return build_result(summary, output)


# --------------------------------------------------------------------------- read tools


def _score(value: float) -> float:
    """IF-UI-2: scores show 2 decimals."""
    return round(value, 2)


def _excluded(count: int) -> list[SummaryPart]:
    """At most one sentence, so a summary stays within 3 parts."""
    if count == 0:
        return []
    return [
        sentence(
            _count(count, "candidate") + " left out as private, unavailable or unsuitable.",
            count,
        )
    ]


def _ranked_summary(found: SummaryPart, excluded: list[SummaryPart]) -> list[SummaryPart]:
    return [found, *excluded, SERVER_SCORES]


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
    excluded = _excluded(result.excluded_count)
    if not items:
        return build_result([sentence("No similar videos were found."), *excluded], output)
    found = sentence("Found " + _count(len(items), "similar video") + ", best first.", len(items))
    return build_result(_ranked_summary(found, excluded), output)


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
    excluded = _excluded(result.excluded_count)
    if not items:
        return build_result([sentence("No similar channels were found."), *excluded], output)
    found = sentence("Found " + _count(len(items), "similar channel") + ", best first.", len(items))
    return build_result(_ranked_summary(found, excluded), output)


def recommendations_result(result: Recommendations | InsufficientData) -> CallToolResult:
    """FR-3.4 and FR-3.6. Below 10 activity items this is a notice, not an error."""
    if isinstance(result, InsufficientData):
        output = RecommendVideosOutput(activity_count=result.count, needs_topic=True, items=[])
        summary = [
            sentence(
                "Only " + _count(result.count, "activity item") + " found in your likes,"
                " playlists and subscriptions, which is too few to recommend from.",
                result.count,
            ),
            sentence("Ask the user for a topic instead."),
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
    # excluded_count also counts videos the user already liked or saved to a playlist.
    excluded: list[SummaryPart] = []
    if result.excluded_count:
        excluded = [
            sentence(
                _count(result.excluded_count, "candidate") + " left out because you already"
                " have them, or they are private, unavailable or unsuitable.",
                result.excluded_count,
            )
        ]
    if not items:
        nothing = sentence(
            "No video to recommend: none of the search results matched your activity."
        )
        return build_result([nothing, *excluded], output)
    found = sentence("Recommended " + _count(len(items), "video") + ", best first.", len(items))
    return build_result(_ranked_summary(found, excluded), output)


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
        sentence(
            _count(usage.searches_used, "search", "searches")
            + " and "
            + _count(usage.units_used, "unit")
            + " used today.",
            usage.searches_used,
            usage.units_used,
        ),
        sentence(
            _count(usage.searches_remaining, "search", "searches")
            + " and "
            + _count(usage.units_remaining, "unit")
            + " remain.",
            usage.searches_remaining,
            usage.units_remaining,
        ),
    ]
    return build_result(summary, output)


# --------------------------------------------------------------------------- FR-4


def _metrics_out(metrics: EngagementMetrics) -> EngagementMetricsOut:
    return EngagementMetricsOut(
        period=PeriodOut(
            start=format_date(metrics.period.start), end=format_date(metrics.period.end)
        ),
        top_channels=[
            ChannelCountOut(
                channel_id=row.channel_id,
                videos=row.videos,
                untrusted=UntrustedChannelText(title=row.channel_title.text),
            )
            for row in metrics.top_channels
        ],
        top_categories=[
            CategoryCountOut(
                category_id=row.category_id, title=row.category_title, videos=row.videos
            )
            for row in metrics.top_categories
        ],
        monthly_trend=[
            MonthCountOut(month=row.month, liked=row.liked, new_subscriptions=row.new_subscriptions)
            for row in metrics.monthly_trend
        ],
        duration_histogram=dict(metrics.duration_histogram),
        excluded_videos=metrics.excluded_videos,
    )


def engagement_result(report: EngagementReport) -> CallToolResult:
    """FR-4.6, TBD-15: every field is present even for an empty period, and the numbers are
    labelled as calculated by this server, not by YouTube."""
    current = _metrics_out(report.current)
    output = AnalyseEngagementOutput(
        **current.model_dump(),
        comparison=None if report.comparison is None else _metrics_out(report.comparison),
        # pydantic checks each name against ReadLimit at run time
        limits_reached=cast(list[ReadLimit], list(report.limits_reached)),
    )
    liked = sum(row.liked for row in report.current.monthly_trend)
    new_subscriptions = sum(row.new_subscriptions for row in report.current.monthly_trend)
    # sentence(): only the dates and numbers are values, so a channel named like our own
    # wording ("Second period") cannot fail the SEC-5 check. The nouns are template text.
    videos = "video" if liked == 1 else "videos"
    subs = "subscription" if new_subscriptions == 1 else "subscriptions"
    summary: list[SummaryPart] = [
        sentence(
            f"Between {{}} and {{}} you liked {{}} {videos} and added {{}} {subs}.",
            output.period.start,
            output.period.end,
            liked,
            new_subscriptions,
        )
    ]
    if report.comparison is not None:
        summary.append(sentence("A second period is included under comparison."))
    if report.limits_reached:
        summary.append(
            sentence(
                "These figures are calculated by this server, not by YouTube, from capped"
                " reads, so they may be incomplete; limits_reached names the caps that were hit."
            )
        )
    else:
        summary.append(sentence("These figures are calculated by this server, not by YouTube."))
    return build_result(summary, output)
