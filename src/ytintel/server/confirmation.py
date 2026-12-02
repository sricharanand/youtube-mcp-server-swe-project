"""create_playlist step 3: ask the user directly, when the client can (IF-UI-5, ADR-0005).

- No elicitation capability: nothing to ask. The token (step 2) and the skill's own
  confirmation turn (SK-2.2) carry the confirmation (TBD-9 option b).
- 2026-07-28 clients: the first pass returns an InputRequiredResult; the client asks the
  user and re-sends the whole call, and the answer arrives in ctx.input_responses. The
  answer only counts if the sealed request_state is the one we issued for this preview.
- Older clients: ctx.elicit() pushes the question and waits for the answer.
- Only "accept" with ok == true goes on. Decline, cancel, a missing or malformed answer:
  CONFIRMATION_INVALID, nothing written, and the token stays issued (IF-UI-5 AC-2).

The question shows only the count and the title: numbers and the client's own title,
never YouTube text (SEC-5).
"""

from __future__ import annotations

import logging

import anyio.from_thread
from mcp.server.mcpserver import Context
from mcp_types import (
    ElicitRequest,
    ElicitRequestFormParams,
    ElicitResult,
    InputRequiredResult,
)
from mcp_types.version import MODERN_PROTOCOL_VERSIONS
from pydantic import BaseModel, Field

from ytintel.domain.errors import ErrorCode, YtIntelError
from ytintel.domain.models import PendingPreview

log = logging.getLogger(__name__)

CONFIRM_KEY = "confirm"


class Confirm(BaseModel):
    ok: bool = Field(description="Create this private playlist in your YouTube account?")


def question(preview: PendingPreview, title: str) -> str:
    count = len(preview.video_ids)
    videos = "1 video" if count == 1 else f"{count} videos"
    return (
        f'Create a private YouTube playlist titled "{title}" with {videos}?'
        " Nothing is created unless you accept."
    )


def _declined(case: str) -> YtIntelError:
    return YtIntelError(ErrorCode.CONFIRMATION_INVALID, case=case)


def supports_elicitation(ctx: Context) -> bool:
    caps = ctx.client_capabilities
    return caps is not None and caps.elicitation is not None


def ask(ctx: Context, preview: PendingPreview, title: str) -> InputRequiredResult | None:
    """None: the user accepted, or there is no way to ask. An InputRequiredResult: return
    it as the tool's answer this round. Raises CONFIRMATION_INVALID when not accepted.

    Runs on the SDK's worker thread (the tools are sync), so the legacy push call is
    sent back to the event loop with anyio.from_thread."""
    if not supports_elicitation(ctx):
        return None
    if ctx.protocol_version in MODERN_PROTOCOL_VERSIONS:
        return _ask_modern(ctx, preview, title)
    answer = anyio.from_thread.run(ctx.elicit, question(preview, title), Confirm)
    if answer.action != "accept" or not answer.data.ok:
        log.info("Elicitation not accepted: %s", answer.action)
        raise _declined(f"elicitation_{answer.action}")
    return None


def _ask_modern(ctx: Context, preview: PendingPreview, title: str) -> InputRequiredResult | None:
    answer = (ctx.input_responses or {}).get(CONFIRM_KEY)
    if answer is None:
        # First pass. Nothing has been written, and the token is still issued.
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
    if not isinstance(answer, ElicitResult) or answer.action != "accept":
        action = answer.action if isinstance(answer, ElicitResult) else "malformed"
        log.info("Elicitation not accepted: %s", action)
        raise _declined(f"elicitation_{action}")
    if (answer.content or {}).get("ok") is not True:
        raise _declined("elicitation_not_ok")
    return None
