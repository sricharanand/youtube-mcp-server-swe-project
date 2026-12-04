"""The 7 tools: names, titles, descriptions, annotations and handlers (IF-SW-1, IF-SW-3, IF-UI-8).

- TOOL_SPECS is in the order of SRS Table 3.3-A. MCPServer lists tools in the order they
  were registered, so tools/list returns this order on every call (IF-SW-3).
- Each tool's published input schema is its model from server/inputs.py, and the SDK's
  own argument check uses the same model, so the two can't disagree (IF-SW-2).
- validate_tool_call() is a server middleware. It runs before the SDK looks at a call and
  answers an unknown tool name or bad arguments with our INVALID_INPUT, so the tool body
  (and every API call behind it) never runs (IF-SW-1, SEC-2). Without it, the SDK answers
  with its own text, which repeats the rejected value ([[mcp-sdk-argument-validation]]).

Handlers get their adapters from ytintel.container. All 7 tools are wired.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from typing import Any

from mcp.server.context import CallNext, HandlerResult, ServerRequestContext
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.tools import Tool
from mcp.server.mcpserver.utilities.func_metadata import ArgModelBase, FuncMetadata
from mcp.types import CallToolResult, ToolAnnotations
from mcp_types import InputRequiredResult
from pydantic import BaseModel

from ytintel import container
from ytintel.domain import cost_model
from ytintel.domain.errors import ErrorCode, YtIntelError
from ytintel.domain.ids import InvalidReference, parse_channel_ref, parse_video_ref
from ytintel.domain.models import CostEstimate, Period, PlaylistConstraints, VideoId
from ytintel.observability.logging import register_secret, tool_call
from ytintel.server import confirmation, presenters
from ytintel.server.errors import error_result, tool_boundary
from ytintel.server.inputs import (
    ACCEPTED,
    INPUT_MODELS,
    AnalyseEngagementInput,
    CreatePlaylistInput,
    FindSimilarChannelsInput,
    FindSimilarVideosInput,
    PreviewPlaylistInput,
    RecommendVideosInput,
    parse_arguments,
)
from ytintel.server.outputs import OUTPUT_MODELS
from ytintel.services import (
    engagement,
    playlist_create,
    playlist_preview,
    quota_status,
    recommend,
    similar_channels,
    similar_videos,
)

log = logging.getLogger(__name__)

Handler = Callable[[Context, Any], CallToolResult | InputRequiredResult]


@dataclass(frozen=True, slots=True)
class ToolSpec:
    name: str
    title: str
    description: str  # at most 2 sentences (IF-UI-8)
    annotations: ToolAnnotations
    handler: Handler
    cost_note: str  # anything the numbers alone don't say; the numbers come from cost_model
    errors: tuple[ErrorCode, ...]  # codes this tool can return (Table 4.6-A)

    @property
    def input_model(self) -> type[BaseModel]:
        return INPUT_MODELS[self.name]

    @property
    def quota_cost(self) -> str:
        """What docs/tools.md publishes, built from cost_model so the two cannot disagree."""
        return " ".join(part for part in (QUOTA_COSTS[self.name], self.cost_note) if part)

    @property
    def output_model(self) -> type[BaseModel]:
        return OUTPUT_MODELS[self.name]


# --------------------------------------------------------------------------- quota costs


def _cost_text(estimate: CostEstimate) -> str:
    """One sentence for the worst case pre-flight reserves before the first call."""
    if estimate.searches == 0 and estimate.units == 0:
        return "None."
    searches = "" if estimate.searches == 0 else f"{estimate.searches} searches and "
    return f"At most {searches}{estimate.units} units, reserved before the first call (AUTH-7)."


QUOTA_COSTS: Mapping[str, str] = {
    "find_similar_videos": _cost_text(cost_model.similar_videos()),
    "find_similar_channels": _cost_text(cost_model.similar_channels()),
    "recommend_videos": _cost_text(cost_model.recommend()),
    "analyse_engagement": _cost_text(cost_model.engagement()),
    "preview_playlist": _cost_text(cost_model.preview()),
    "create_playlist": (
        f"No searches. 1 unit to check the channel, {cost_model.PLAYLIST_WRITE_COST} for the"
        f" playlist and {cost_model.PLAYLIST_WRITE_COST} per video:"
        f" {cost_model.create_playlist(10).units} units for 10 videos."
    ),
    "get_quota_status": _cost_text(cost_model.quota_status()),
}
"""Table 3.3-A order. The numbers are cost_model's, so docs/tools.md cannot drift from
what pre-flight actually reserves."""


# --------------------------------------------------------------------------- handlers


def _get_quota_status(ctx: Context, _args: Any) -> CallToolResult:
    log.info("Client protocol version: %s", ctx.protocol_version)  # stderr only (IF-COM-1)
    deps = container.current()
    return presenters.quota_result(quota_status.get_quota_status(deps.ledger, deps.clock))


def _find_similar_videos(_ctx: Context, args: FindSimilarVideosInput) -> CallToolResult:
    try:
        video_id = parse_video_ref(args.video)
    except InvalidReference:  # the bad value is not repeated back (SEC-6)
        raise YtIntelError(
            ErrorCode.INVALID_INPUT, details={"field": "video", "accepted": ACCEPTED["video"]}
        ) from None
    deps = container.current()
    result = similar_videos.run(
        VideoId(video_id),
        limit=args.limit,
        provider=deps.provider,
        ledger=deps.ledger,
        clock=deps.clock,
    )
    return presenters.similar_videos_result(result)


def _find_similar_channels(_ctx: Context, args: FindSimilarChannelsInput) -> CallToolResult:
    try:
        ref = parse_channel_ref(args.channel)
    except InvalidReference:
        raise YtIntelError(
            ErrorCode.INVALID_INPUT, details={"field": "channel", "accepted": ACCEPTED["channel"]}
        ) from None
    deps = container.current()
    result = similar_channels.run(
        ref, limit=args.limit, provider=deps.provider, ledger=deps.ledger, clock=deps.clock
    )
    return presenters.similar_channels_result(result)


def _recommend_videos(_ctx: Context, args: RecommendVideosInput) -> CallToolResult:
    deps = container.current()
    result = recommend.run(
        limit=args.limit, provider=deps.provider, ledger=deps.ledger, clock=deps.clock
    )
    return presenters.recommendations_result(result)


def _analyse_engagement(_ctx: Context, args: AnalyseEngagementInput) -> CallToolResult:
    deps = container.current()

    def period(given: Any) -> Period | None:
        return None if given is None else Period(given.start, given.end)

    report = engagement.run(
        period(args.period),
        period(args.compare_period),
        provider=deps.provider,
        ledger=deps.ledger,
        clock=deps.clock,
    )
    return presenters.engagement_result(report)


def _preview_playlist(_ctx: Context, args: PreviewPlaylistInput) -> CallToolResult:
    deps = container.current()
    ids = args.candidate_video_ids
    result = playlist_preview.run(
        PlaylistConstraints(
            topic=args.topic,
            total_minutes=args.total_minutes,
            max_video_minutes=args.max_video_minutes,
            language=args.language,
            candidate_video_ids=tuple(VideoId(i) for i in ids) if ids else None,
        ),
        provider=deps.provider,
        ledger=deps.ledger,
        previews=deps.previews,
        clock=deps.clock,
    )
    if result.token is not None:
        # The raw token goes into this result and nowhere else: from now on every log
        # line has it blanked out (SEC-6 AC-3).
        register_secret(result.token)
    return presenters.preview_result(result)


def _create_playlist(
    ctx: Context, args: CreatePlaylistInput
) -> CallToolResult | InputRequiredResult:
    """The 9 steps are listed in services/playlist_create.py. Step 1 is the middleware."""
    deps = container.current()
    preview = playlist_create.check_token(  # step 2
        args.confirmation_token, deps.previews, deps.clock.now()
    )
    # Step 3 (IF-UI-5, ADR-0005): ask the user directly if the client can. A 2026-era
    # client gets the question back and re-sends the call; steps 1 and 2 above are
    # read-only, so running them again is harmless.
    asking = confirmation.ask(ctx, preview, args.title or preview.default_title)
    if asking is not None:
        return asking
    created = playlist_create.create(  # steps 4 to 9
        preview,
        args.title,
        provider=deps.provider,
        ledger=deps.ledger,
        previews=deps.previews,
        clock=deps.clock,
        ensure_write_scope=deps.ensure_write_scope,
    )
    return presenters.created_result(created, args.title or preview.default_title)


# --------------------------------------------------------------------------- the 7 tools

E = ErrorCode
# Every tool can return these two; tools that call YouTube can also run out of quota or
# meet a Google outage.
_ALWAYS = (E.INVALID_INPUT, E.INTERNAL_ERROR)
_CALLS_YOUTUBE = (E.QUOTA_INSUFFICIENT, E.QUOTA_EXCEEDED, E.UPSTREAM_ERROR)


def _codes(*codes: ErrorCode) -> tuple[ErrorCode, ...]:
    """The given codes plus _ALWAYS, in Table 4.6-A order."""
    chosen = set(codes) | set(_ALWAYS)
    return tuple(code for code in ErrorCode if code in chosen)


# Reads the user's own YouTube data or public YouTube data, and changes nothing.
_READS_YOUTUBE = ToolAnnotations(read_only_hint=True, open_world_hint=True)

TOOL_SPECS: tuple[ToolSpec, ...] = (
    ToolSpec(
        name="find_similar_videos",
        title="Find similar videos",
        description=(
            "Find public YouTube videos similar to one video, given as a URL or an"
            " 11-character video ID. Each result has an overall score and the 4 feature"
            " scores behind it."
        ),
        annotations=_READS_YOUTUBE,
        handler=_find_similar_videos,
        cost_note="",
        errors=_codes(E.RESOURCE_UNAVAILABLE, *_CALLS_YOUTUBE),
    ),
    ToolSpec(
        name="find_similar_channels",
        title="Find similar channels",
        description=(
            "Find YouTube channels similar to one channel, given as a URL, @handle or"
            " channel ID. Each result has an overall score and the 3 feature scores behind it."
        ),
        annotations=_READS_YOUTUBE,
        handler=_find_similar_channels,
        cost_note="",
        errors=_codes(E.RESOURCE_UNAVAILABLE, *_CALLS_YOUTUBE),
    ),
    ToolSpec(
        name="recommend_videos",
        title="Recommend videos",
        description=(
            "Recommend videos from the signed-in user's likes, subscriptions and playlists,"
            " each with a reason. With too little activity, it asks for a topic instead."
        ),
        annotations=_READS_YOUTUBE,
        handler=_recommend_videos,
        cost_note="Needs the user's own activity, so it also needs a sign-in.",
        errors=_codes(E.AUTH_REQUIRED, *_CALLS_YOUTUBE),
    ),
    ToolSpec(
        name="analyse_engagement",
        title="Analyse engagement",
        description=(
            "Report the signed-in user's top channels and categories, monthly trend and"
            " video-length mix for a period (default: the last 12 months), optionally"
            " compared with a second period. Reads at most the 200 most recent likes,"
            " 200 subscriptions and 5 playlists of 50 videos, and limits_reached says"
            " when a cap was hit, so counts may be incomplete."
        ),
        annotations=_READS_YOUTUBE,
        handler=_analyse_engagement,
        cost_note="Needs the user's own activity, so it also needs a sign-in.",
        errors=_codes(E.AUTH_REQUIRED, *_CALLS_YOUTUBE),
    ),
    ToolSpec(
        name="preview_playlist",
        title="Preview a playlist",
        description=(
            "Propose a playlist for a topic, total length, maximum video length and"
            " language, and return it with a confirmation token. Nothing is created in"
            " the user's account."
        ),
        annotations=_READS_YOUTUBE,
        handler=_preview_playlist,
        cost_note=(
            "With candidate_video_ids there is no search at all: 1 unit per 50 IDs (ADR-0009)."
        ),
        errors=_codes(*_CALLS_YOUTUBE),
    ),
    ToolSpec(
        name="create_playlist",
        title="Create the previewed playlist",
        description=(
            "Create the latest previewed playlist as a private playlist; this changes the"
            " user's YouTube account. Call it only after the user has confirmed the"
            " preview, passing that preview's confirmation token."
        ),
        annotations=ToolAnnotations(
            read_only_hint=False,
            destructive_hint=False,  # adds a playlist; never edits or deletes (SAFE-1)
            idempotent_hint=False,
            open_world_hint=True,
        ),
        handler=_create_playlist,
        cost_note="",
        errors=_codes(
            E.AUTH_REQUIRED,
            E.INSUFFICIENT_SCOPE,
            E.NO_CHANNEL,
            E.CONFIRMATION_INVALID,
            *_CALLS_YOUTUBE,
        ),
    ),
    ToolSpec(
        name="get_quota_status",
        title="Get quota status",
        description=(
            "Report today's YouTube API quota: searches and units used and left, and when"
            " it resets. It costs no quota."
        ),
        annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False),
        handler=_get_quota_status,
        cost_note="Reads the local ledger, never YouTube.",
        errors=_codes(),
    ),
)

TOOLS_BY_NAME: Mapping[str, ToolSpec] = {spec.name: spec for spec in TOOL_SPECS}


# --------------------------------------------------------------------------- registration


def build_tool(spec: ToolSpec) -> Tool:
    """One SDK Tool whose schema and argument check both come from spec.input_model."""
    input_model = spec.input_model
    # The SDK calls arg_model.model_validate() and then model_dump_one_level(); mixing
    # ArgModelBase into our model gives it both with our fields and validators.
    arg_model = type(f"{input_model.__name__}Arguments", (input_model, ArgModelBase), {})

    def call(ctx: Context, **fields: Any) -> CallToolResult | InputRequiredResult:
        # tool_call labels ledger entries with this tool and logs one line per call
        # (QA-OBS-1). It sits inside tool_boundary so it sees the failure's code.
        with tool_call(spec.name):
            return spec.handler(ctx, input_model.model_validate(fields))

    call.__name__ = spec.name  # tool_boundary logs failures under this name
    return Tool(
        fn=tool_boundary(call),
        name=spec.name,
        title=spec.title,
        description=spec.description,
        parameters=input_model.model_json_schema(),
        fn_metadata=FuncMetadata(arg_model=arg_model, output_model=spec.output_model),
        is_async=False,
        context_kwarg="ctx",
        annotations=spec.annotations,
    )


def build_tools() -> list[Tool]:
    return [build_tool(spec) for spec in TOOL_SPECS]


# --------------------------------------------------------------------------- middleware

_ACCEPTED_TOOL = "one of the 7 tools from tools/list"


async def validate_tool_call(
    ctx: ServerRequestContext[Any, Any], call_next: CallNext
) -> HandlerResult:
    """Check every tools/call with our models before the SDK or a tool sees it."""
    if ctx.method != "tools/call" or not isinstance(ctx.params, dict):
        return await call_next(ctx)
    name = ctx.params.get("name")
    if not isinstance(name, str) or name not in TOOLS_BY_NAME:
        # The client chose the name, so it isn't repeated back (SEC-6).
        log.info("Rejected a call to an unknown tool")
        return error_result(ErrorCode.INVALID_INPUT, {"field": "name", "accepted": _ACCEPTED_TOOL})
    try:
        arguments = parse_arguments(name, ctx.params.get("arguments"))
    except YtIntelError as err:
        log.info("Tool %s rejected its arguments: %s", name, err.details.get("field"))
        return error_result(err.code, err.details)
    # Hand on the checked values (trimmed text, duplicate IDs dropped), not the raw ones.
    params = {**ctx.params, "arguments": arguments.model_dump(mode="json", exclude_unset=True)}
    return await call_next(replace(ctx, params=params))
