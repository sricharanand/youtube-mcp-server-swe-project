"""Input models for the 7 tools (SEC-2, IF-SW-2, IF-SW-4, SAFE-2).

The AI client's arguments are not trusted. Every argument is checked here before any
API call, and anything invalid becomes INVALID_INPUT with 0 calls (SEC-2).

- One model per tool, in the order of SRS Table 3.3-A (INPUT_MODELS).
- Unknown arguments are rejected (extra="forbid"). So create_playlist can never take a
  visibility (SAFE-2) or a list of videos (IF-SW-4).
- parse_arguments() turns a ValidationError into YtIntelError(INVALID_INPUT) whose details
  name the field and the accepted format or limit. It never repeats the rejected value.

Video and channel references are only length-checked here. Parsing a URL, handle or ID
into an ID is domain/ids.py's job (FR-1.1, FR-2.1).

Why not rely on the SDK alone: MCPServer validates arguments against the tool signature
before our code runs. On failure it answers "Error executing tool X: ..." with pydantic's
text, including the rejected value, not our INVALID_INPUT. So the middleware in
server/tools.py sends every call through parse_arguments() first.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from datetime import date
from typing import Annotated, Any

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    Strict,
    StringConstraints,
    ValidationError,
    field_validator,
    model_validator,
)

from ytintel.domain.engagement import MAX_PERIOD_MONTHS
from ytintel.domain.errors import ErrorCode, YtIntelError

MAX_LIMIT = 50
DEFAULT_LIMIT = 10
MAX_TOPIC_LENGTH = 200  # SEC-2
MAX_REFERENCE_LENGTH = 2048  # a URL; the real format check is in domain/ids.py
MAX_CANDIDATE_IDS = 50  # ADR-0009, counted before duplicates are removed
MAX_TITLE_LENGTH = 150  # YouTube's limit for playlist titles
MAX_TOKEN_LENGTH = 128  # well above secrets.token_urlsafe(32); the store decides validity

_DATE_TEXT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")

Limit = Annotated[int, Strict(), Field(ge=1, le=MAX_LIMIT)]
PositiveMinutes = Annotated[int, Strict(), Field(gt=0)]
Reference = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_REFERENCE_LENGTH)
]
BareVideoId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{11}$")]
Language = Annotated[
    str,
    StringConstraints(strip_whitespace=True, pattern=r"^[A-Za-z]{2,3}(-[A-Za-z0-9]{1,8})*$"),
]


def _published_schema(schema: dict[str, Any]) -> None:
    """What clients see (IF-SW-2): each argument described by its accepted format or
    limit. Class docstrings are notes for developers and are left out."""
    schema.pop("description", None)
    for name, prop in schema.get("properties", {}).items():
        if name in ACCEPTED:
            text = ACCEPTED[name]
            prop["description"] = text[0].upper() + text[1:] + "."


class _Input(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", json_schema_extra=_published_schema)


# --------------------------------------------------------------------------- one per tool


class FindSimilarVideosInput(_Input):
    """FR-1: a seed video as a watch, youtu.be or Shorts URL, or an 11-character ID."""

    video: Reference
    limit: Limit = DEFAULT_LIMIT


class FindSimilarChannelsInput(_Input):
    """FR-2: a seed channel as a URL, @handle or ID."""

    channel: Reference
    limit: Limit = DEFAULT_LIMIT


class RecommendVideosInput(_Input):
    """FR-3."""

    limit: Limit = DEFAULT_LIMIT


class PeriodInput(_Input):
    """Both dates inclusive, YYYY-MM-DD."""

    start: date
    end: date

    @field_validator("start", "end", mode="before")
    @classmethod
    def _plain_date_text(cls, value: Any) -> Any:
        """Only "YYYY-MM-DD" text: no datetimes, and no numbers read as days since 1970."""
        if not isinstance(value, str) or not _DATE_TEXT.fullmatch(value):
            raise ValueError("expected a date as YYYY-MM-DD")
        return value

    @model_validator(mode="after")
    def _start_not_after_end(self) -> PeriodInput:
        if self.start > self.end:
            raise ValueError("start must not be after end")
        return self


class AnalyseEngagementInput(_Input):
    """FR-4. No period means the last 12 months (FR-4.1); the service fills it in.

    That holds with a comparison too: compare_period alone compares the last 12 months
    with compare_period (FR-4.5).
    """

    period: PeriodInput | None = None
    compare_period: PeriodInput | None = None


class PreviewPlaylistInput(_Input):
    """FR-5.1 constraints, plus the optional candidate_video_ids of ADR-0009."""

    topic: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_TOPIC_LENGTH)
    ]
    total_minutes: PositiveMinutes
    max_video_minutes: PositiveMinutes
    language: Language
    candidate_video_ids: (
        Annotated[list[BareVideoId], Field(min_length=1, max_length=MAX_CANDIDATE_IDS)] | None
    ) = None

    @field_validator("candidate_video_ids")
    @classmethod
    def _drop_duplicates(cls, ids: list[str] | None) -> list[str] | None:
        """After the 50 limit is checked: keep the first of each ID, in order (ADR-0009)."""
        return None if ids is None else list(dict.fromkeys(ids))


class CreatePlaylistInput(_Input):
    """IF-SW-4: only the token and an optional title. No visibility (SAFE-2), no videos."""

    confirmation_token: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_TOKEN_LENGTH)
    ]
    title: (
        Annotated[
            str,
            StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_TITLE_LENGTH),
        ]
        | None
    ) = None


class GetQuotaStatusInput(_Input):
    """AUTH-6: no arguments."""


INPUT_MODELS: dict[str, type[_Input]] = {
    "find_similar_videos": FindSimilarVideosInput,
    "find_similar_channels": FindSimilarChannelsInput,
    "recommend_videos": RecommendVideosInput,
    "analyse_engagement": AnalyseEngagementInput,
    "preview_playlist": PreviewPlaylistInput,
    "create_playlist": CreatePlaylistInput,
    "get_quota_status": GetQuotaStatusInput,
}
"""Table 3.3-A order (IF-SW-3)."""


# --------------------------------------------------------------------------- validation


# What to tell the user for a field whose format (not a number limit) was wrong.
ACCEPTED: dict[str, str] = {
    "video": "a YouTube watch, youtu.be or Shorts URL, or an 11-character video ID",
    "channel": "a YouTube channel URL, an @handle or a channel ID",
    "limit": f"a whole number from 1 to {MAX_LIMIT}",
    "start": "a date as YYYY-MM-DD",
    "end": "a date as YYYY-MM-DD",
    "period": (
        f"start and end dates as YYYY-MM-DD, start not after end, at most {MAX_PERIOD_MONTHS} "
        "months; omit for the last 12 months"
    ),
    "compare_period": (
        f"start and end dates as YYYY-MM-DD, at most {MAX_PERIOD_MONTHS} months, not overlapping "
        "period (or the last 12 months when period is omitted)"
    ),
    "topic": f"text of 1 to {MAX_TOPIC_LENGTH} characters",
    "total_minutes": "a whole number of minutes above 0",
    "max_video_minutes": "a whole number of minutes above 0",
    "language": 'a language code such as "en" or "pt-BR"',
    "candidate_video_ids": f"1 to {MAX_CANDIDATE_IDS} bare 11-character video IDs",
    "confirmation_token": "the confirmation_token from the latest preview",
    "title": f"text of 1 to {MAX_TITLE_LENGTH} characters",
}

_LIMIT_KEYS = ("le", "max_length")
_MAX_FIELD_NAME = 64


def parse_arguments(tool: str, arguments: Mapping[str, Any] | None) -> _Input:
    """Validate one tool call's arguments, or raise YtIntelError(INVALID_INPUT).

    Details carry ``field`` and, where it applies, ``limit`` (the maximum) or
    ``accepted`` (the format). The rejected value is never included.
    """
    model = INPUT_MODELS[tool]
    try:
        return model.model_validate(dict(arguments or {}))
    except ValidationError as exc:
        raise _invalid_input(exc) from None


def _invalid_input(exc: ValidationError) -> YtIntelError:
    error = exc.errors(include_input=False, include_url=False)[0]
    if error["type"] == "extra_forbidden":
        # The client chose the unknown name, so it is never repeated back: name the
        # object it was sent to instead.
        field = _field_name(error["loc"][:-1]) if len(error["loc"]) > 1 else "arguments"
    else:
        field = _field_name(error["loc"])
    details: dict[str, object] = {"field": field}
    ctx = error.get("ctx") or {}
    limit = next((ctx[key] for key in _LIMIT_KEYS if key in ctx), None)
    if isinstance(limit, int) and not isinstance(limit, bool):
        details["limit"] = limit
    if error["type"] == "extra_forbidden":
        details["accepted"] = "only the documented arguments of this tool"
    elif field.rsplit(".", 1)[-1] in ACCEPTED:
        details["accepted"] = ACCEPTED[field.rsplit(".", 1)[-1]]
    return YtIntelError(ErrorCode.INVALID_INPUT, case=error["type"], details=details)


def _field_name(loc: tuple[int | str, ...]) -> str:
    """Dotted path without list positions or pydantic's union branch names."""
    parts = [
        str(part)
        for part in loc
        if isinstance(part, str) and not part.startswith(("list[", "function-"))
    ]
    name = ".".join(parts) or "arguments"
    return name[:_MAX_FIELD_NAME]
