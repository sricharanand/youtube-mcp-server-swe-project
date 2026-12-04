"""create_playlist step 3: ask the user directly, when the client can (IF-UI-5, ADR-0005).

- No form elicitation: nothing to ask. The token (step 2) and the skill's own confirmation
  turn (SK-2.2) carry the confirmation (TBD-9 option b). A client that declares only
  URL-mode elicitation is in this group: it cannot answer a form question. A bare
  ``elicitation: {}`` means form, as the spec says.
- 2026-07-28 clients: the first pass returns an InputRequiredResult; the client asks the
  user and re-sends the whole call, and the answer arrives in ctx.input_responses. The
  answer only counts if the sealed request_state is the one we issued for this preview.
  A retry that carries our request_state but no answer is refused, not asked again.
- Older clients: ctx.elicit() pushes the question and waits for the answer.
- Only "accept" with ok exactly true goes on. "yes", "true" or 1 are not true. Decline,
  cancel, a missing or malformed answer, or an error from the client: CONFIRMATION_INVALID,
  nothing written, and the token stays issued (IF-UI-5 AC-2).

The question shows the count, total duration and title (IF-UI-5). The server adds no
YouTube text of its own (SEC-5). The title is the client's argument, so it is untrusted:
it is put on one line, its quotes are made plain and it is shortened, so it cannot
reshape the question.
"""

from __future__ import annotations

import logging
import re
import unicodedata

import anyio.from_thread
from mcp.server.mcpserver import Context
from mcp.shared.exceptions import MCPError
from mcp_types import (
    ElicitRequest,
    ElicitRequestFormParams,
    ElicitResult,
    InputRequiredResult,
)
from mcp_types.version import MODERN_PROTOCOL_VERSIONS
from pydantic import BaseModel, Field, ValidationError

from ytintel.domain.errors import ErrorCode, YtIntelError
from ytintel.domain.models import PendingPreview
from ytintel.observability.context import current_call
from ytintel.server.envelope import format_duration

log = logging.getLogger(__name__)

CONFIRM_KEY = "confirm"
MAX_SHOWN_TITLE = 80  # characters of the title shown in the question
INPUT_REQUIRED = "input_required"  # log outcome of a round that only asks the question

_CONTROL_OR_SPACE = re.compile(r"[\s\x00-\x1f\x7f-\x9f]+")
# Characters that look like a double quote, so a title cannot seem to close ours early.
_QUOTE_LIKE = str.maketrans(
    dict.fromkeys('"\u201c\u201d\u201e\u201f\u2033\u2036\uff02\u00ab\u00bb', "'")
)


class Confirm(BaseModel):
    # strict: only a JSON true counts. Lax mode would turn "yes" or 1 into True.
    ok: bool = Field(
        strict=True, description="Create this private playlist in your YouTube account?"
    )


def shown_title(title: str) -> str:
    """One line, plain quotes, at most MAX_SHOWN_TITLE characters. Format characters
    (Unicode category Cf, such as U+202E right-to-left override) are dropped, so the title
    cannot reorder the rest of the question on screen."""
    visible = "".join(c for c in title if unicodedata.category(c) != "Cf")
    flat = _CONTROL_OR_SPACE.sub(" ", visible).strip().translate(_QUOTE_LIKE)
    if len(flat) > MAX_SHOWN_TITLE:
        flat = flat[: MAX_SHOWN_TITLE - 1].rstrip() + "…"
    return flat


def question(preview: PendingPreview, title: str) -> str:
    count = len(preview.video_ids)
    videos = "1 video" if count == 1 else f"{count} videos"
    length = f", {format_duration(preview.total_seconds)} in total" if preview.total_seconds else ""
    return (
        f'Create a private YouTube playlist titled "{shown_title(title)}" with {videos}'
        f"{length}? Nothing is created unless you accept."
    )


def _declined(case: str) -> YtIntelError:
    return YtIntelError(ErrorCode.CONFIRMATION_INVALID, case=case)


def supports_elicitation(ctx: Context) -> bool:
    """Form elicitation only: ``{}`` or ``{"form": {}}`` yes, ``{"url": {}}`` alone no."""
    caps = ctx.client_capabilities
    if caps is None or caps.elicitation is None:
        return False
    elicitation = caps.elicitation
    return elicitation.form is not None or elicitation.url is None


def ask(ctx: Context, preview: PendingPreview, title: str) -> InputRequiredResult | None:
    """None: the user accepted, or there is no way to ask. An InputRequiredResult: return
    it as the tool's answer this round. Raises CONFIRMATION_INVALID when not accepted.

    Runs on the SDK's worker thread (the tools are sync), so the legacy push call is
    sent back to the event loop with anyio.from_thread."""
    if not supports_elicitation(ctx):
        return None
    if ctx.protocol_version in MODERN_PROTOCOL_VERSIONS:
        return _ask_modern(ctx, preview, title)
    _ask_legacy(ctx, preview, title)
    return None


def _ask_legacy(ctx: Context, preview: PendingPreview, title: str) -> None:
    try:
        answer = anyio.from_thread.run(ctx.elicit, question(preview, title), Confirm)
    except (ValidationError, ValueError):
        # An accept with no content, or content that isn't a strict {"ok": bool}.
        log.info("Elicitation answer malformed")
        raise _declined("elicitation_malformed") from None
    except MCPError:
        log.info("Elicitation failed on the client")
        raise _declined("elicitation_error") from None
    if answer.action != "accept" or answer.data.ok is not True:
        log.info("Elicitation not accepted: %s", answer.action)
        raise _declined(f"elicitation_{answer.action}")


def _ask_modern(ctx: Context, preview: PendingPreview, title: str) -> InputRequiredResult | None:
    answer = (ctx.input_responses or {}).get(CONFIRM_KEY)
    if ctx.request_state is None and answer is None:
        # First pass. Nothing has been written, and the token is still issued.
        call = current_call()
        if call is not None:
            call.outcome = INPUT_REQUIRED
        return InputRequiredResult(
            input_requests={
                CONFIRM_KEY: ElicitRequest(
                    params=ElicitRequestFormParams(
                        message=question(preview, title),
                        requested_schema=Confirm.model_json_schema(),
                    )
                )
            },
            request_state=preview.token_hash,
        )
    if ctx.request_state != preview.token_hash:
        # An answer for another preview, or one we never asked for.
        raise _declined("elicitation_state_mismatch")
    if answer is None:
        raise _declined("elicitation_missing")
    if not isinstance(answer, ElicitResult) or answer.action != "accept":
        action = answer.action if isinstance(answer, ElicitResult) else "malformed"
        log.info("Elicitation not accepted: %s", action)
        raise _declined(f"elicitation_{action}")
    if (answer.content or {}).get("ok") is not True:
        raise _declined("elicitation_not_ok")
    return None
