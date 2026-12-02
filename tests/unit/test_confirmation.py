"""create_playlist step 3 on its own (IF-UI-5, ADR-0005)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from mcp_types import ElicitResult, InputRequiredResult

from ytintel.domain.errors import ErrorCode, YtIntelError
from ytintel.domain.models import PendingPreview, TokenStatus, VideoId
from ytintel.server import confirmation

NOW = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)
PREVIEW = PendingPreview(
    token_hash="a" * 64,
    video_ids=(VideoId("vid00000001"), VideoId("vid00000002")),
    default_title="linear algebra",
    created_at=NOW,
    expires_at=NOW + timedelta(minutes=10),
    status=TokenStatus.ISSUED,
)


def ctx(*, responses=None, state=None, elicitation=True):
    caps = SimpleNamespace(elicitation=object() if elicitation else None)
    return SimpleNamespace(
        client_capabilities=caps,
        protocol_version="2026-07-28",
        input_responses=responses,
        request_state=state,
    )


@pytest.mark.req("IF-UI-5")
def test_first_pass_asks_and_seals_the_preview_in_the_state():
    asking = confirmation.ask(ctx(), PREVIEW, "linear algebra")
    assert isinstance(asking, InputRequiredResult)
    assert asking.request_state == PREVIEW.token_hash
    assert "2 videos" in asking.input_requests["confirm"].params.message


@pytest.mark.req("IF-UI-5", "SAFE-3")
def test_an_answer_without_our_state_is_refused():
    yes = {"confirm": ElicitResult(action="accept", content={"ok": True})}
    with pytest.raises(YtIntelError) as caught:
        confirmation.ask(ctx(responses=yes, state="b" * 64), PREVIEW, "linear algebra")
    assert caught.value.code is ErrorCode.CONFIRMATION_INVALID
    assert caught.value.case == "elicitation_state_mismatch"


@pytest.mark.req("IF-UI-5")
def test_an_accepted_answer_with_our_state_goes_on():
    yes = {"confirm": ElicitResult(action="accept", content={"ok": True})}
    assert confirmation.ask(ctx(responses=yes, state=PREVIEW.token_hash), PREVIEW, "t") is None


@pytest.mark.req("TBD-9")
def test_no_capability_means_no_question():
    assert confirmation.ask(ctx(elicitation=False), PREVIEW, "t") is None
