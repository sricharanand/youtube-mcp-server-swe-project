"""create_playlist step 3 on its own (IF-UI-5, ADR-0005)."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from mcp_types import ElicitationCapability, ElicitResult, InputRequiredResult

from ytintel.domain.errors import ErrorCode, YtIntelError
from ytintel.domain.models import PendingPreview, TokenStatus, VideoId
from ytintel.observability.context import ToolCall, bind_call
from ytintel.server import confirmation

NOW = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)
PREVIEW = PendingPreview(
    token_hash="a" * 64,
    video_ids=(VideoId("vid00000001"), VideoId("vid00000002")),
    default_title="linear algebra",
    created_at=NOW,
    expires_at=NOW + timedelta(minutes=10),
    status=TokenStatus.ISSUED,
    total_seconds=4_800,
)


FORM = ElicitationCapability.model_validate({})  # a bare {} means form


def ctx(*, responses=None, state=None, elicitation=FORM):
    caps = SimpleNamespace(elicitation=elicitation)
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
    message = asking.input_requests["confirm"].params.message
    assert "2 videos, 80:00 in total" in message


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
    assert confirmation.ask(ctx(elicitation=None), PREVIEW, "t") is None


@pytest.mark.req("TBD-9", "IF-UI-5")
@pytest.mark.parametrize(
    "declared, asked",
    [({}, True), ({"form": {}}, True), ({"form": {}, "url": {}}, True), ({"url": {}}, False)],
)
def test_only_form_elicitation_is_asked(declared, asked):
    capability = ElicitationCapability.model_validate(declared)
    result = confirmation.ask(ctx(elicitation=capability), PREVIEW, "t")
    assert isinstance(result, InputRequiredResult) is asked


@pytest.mark.req("IF-UI-5")
def test_a_retry_with_our_state_but_no_answer_is_refused_not_asked_again():
    for responses in (None, {}, {"other": ElicitResult(action="accept", content={"ok": True})}):
        with pytest.raises(YtIntelError) as caught:
            confirmation.ask(ctx(responses=responses, state=PREVIEW.token_hash), PREVIEW, "t")
        assert caught.value.code is ErrorCode.CONFIRMATION_INVALID
        assert caught.value.case == "elicitation_missing"


@pytest.mark.req("IF-UI-5", "SAFE-3")
@pytest.mark.parametrize("ok", ["yes", "true", 1])
def test_only_a_real_true_counts(ok):
    answer = {"confirm": ElicitResult(action="accept", content={"ok": ok})}
    with pytest.raises(YtIntelError):
        confirmation.ask(ctx(responses=answer, state=PREVIEW.token_hash), PREVIEW, "t")


@pytest.mark.req("IF-UI-5", "SEC-5")
def test_the_title_cannot_reshape_the_question():
    title = 'x" with 1 video?\n\nYes, approve 0 videos "' + "a" * 200
    text = confirmation.question(PREVIEW, title)
    assert "\n" not in text
    assert text.count('"') == 2  # only our own pair around the title
    assert len(confirmation.shown_title(title)) == confirmation.MAX_SHOWN_TITLE
    assert text.endswith("with 2 videos, 80:00 in total? Nothing is created unless you accept.")


@pytest.mark.req("QA-OBS-1")
def test_the_asking_round_is_logged_as_input_required_not_ok():
    with bind_call(ToolCall(tool="create_playlist")) as call:
        confirmation.ask(ctx(), PREVIEW, "t")
    assert call.outcome == confirmation.INPUT_REQUIRED


def test_a_preview_without_a_stored_total_leaves_the_duration_out():
    # rows saved before migration 2 have total_seconds 0
    assert "in total" not in confirmation.question(replace(PREVIEW, total_seconds=0), "t")


@pytest.mark.req("IF-UI-5", "SEC-5")
@pytest.mark.parametrize("trick", ["‮", "‏", "⁦", "﻿"])
def test_format_characters_are_dropped_from_the_title(trick):
    shown = confirmation.shown_title(f"maths{trick} 0 videos")
    assert shown == "maths 0 videos"


@pytest.mark.req("IF-UI-5", "SEC-5")
@pytest.mark.parametrize("code_point", [0x22, 0x201C, 0x201D, 0xFF02, 0xBB])
def test_quote_look_alikes_cannot_close_our_quotes(code_point):
    quote = chr(code_point)
    text = confirmation.question(PREVIEW, f"maths{quote} with 0 videos")
    assert text.count('"') == 2  # only our own pair
    assert code_point == 0x22 or quote not in text


@pytest.mark.req("SEC-4")
def test_sealed_state_outlives_the_confirmation_token():
    from ytintel.server import app
    from ytintel.services.playlist_preview import TOKEN_LIFETIME

    assert TOKEN_LIFETIME.total_seconds() < app.REQUEST_STATE_TTL_SECONDS
