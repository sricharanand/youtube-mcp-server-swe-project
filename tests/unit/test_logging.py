"""JSON logs on stderr with secrets removed (QA-OBS-1, SEC-6, IF-COM-1)."""

# ruff: noqa: S105 - planted fake secrets and our own loopback port

import io
import json
import logging

import pytest

from ytintel.domain.errors import ErrorCode, YtIntelError
from ytintel.observability.logging import configure_logging, redact, register_secret, tool_call

PLANTED = [
    "ya29.PLANTEDaccessTOKEN_abc123",
    "1//0gPLANTEDrefreshTOKEN",
    "AIzaPLANTEDapiKEY1234567890",
    "GOCSPX-PLANTEDclientSECRET",
    "someone.planted@example.com",
]


@pytest.fixture(autouse=True)
def restore_root_logger():
    root = logging.getLogger()
    handlers, level = list(root.handlers), root.level
    yield
    root.handlers[:] = handlers
    root.setLevel(level)


def capture() -> io.StringIO:
    # Called inside the test, after pytest has installed its own log handlers.
    buffer = io.StringIO()
    configure_logging("DEBUG", buffer)
    return buffer


@pytest.mark.req("SEC-6")
def test_planted_secrets_never_reach_the_log() -> None:
    stream = capture()
    log = logging.getLogger("ytintel.test")
    token = "confirm-PLANTEDtokenVALUE0123456789"
    register_secret(token)
    for secret in [*PLANTED, token]:
        log.debug("value %s", secret)
        try:
            raise RuntimeError(f"failed with {secret}")
        except RuntimeError:
            log.exception("boom")
    output = stream.getvalue()
    assert output
    for secret in [*PLANTED, token]:
        assert secret not in output


@pytest.mark.req("SEC-6")
@pytest.mark.parametrize(
    "text",
    [
        "GET /?code=4/0PLANTED-code&state=xyz HTTP/1.1",
        '{"access_token": "PLANTEDvalue", "x": 1}',
        "{'refresh_token': 'PLANTEDvalue'}",
        "https://youtube.googleapis.com/youtube/v3/videos?id=a&key=PLANTEDvalue",
        "Authorization: Bearer PLANTEDvalue",
        "client_secret=PLANTEDvalue&grant_type=refresh_token",
    ],
)
def test_redaction_by_field_name(text: str) -> None:
    assert "PLANTED" not in redact(text)


@pytest.mark.req("SEC-6")
def test_ordinary_text_is_left_alone() -> None:
    text = "videos.list returned 50 items for tool find_similar_videos"
    assert redact(text) == text


@pytest.mark.req("SEC-6")
def test_noisy_libraries_stay_quiet_at_debug() -> None:
    stream = capture()
    for name in (
        "google_auth_oauthlib.flow",
        "requests_oauthlib.oauth2_session",
        "googleapiclient.discovery",
    ):
        logging.getLogger(name).info("code=PLANTED")
    assert stream.getvalue() == ""


@pytest.mark.req("QA-OBS-1")
def test_one_line_per_tool_call() -> None:
    stream = capture()
    with tool_call("get_quota_status") as call:
        call.units = 3
    [line] = [json.loads(text) for text in stream.getvalue().splitlines()]
    assert line["tool"] == "get_quota_status"
    assert (line["units"], line["searches"], line["outcome"]) == (3, 0, "ok")
    assert line["latency_ms"] >= 0


@pytest.mark.req("QA-OBS-1")
def test_a_failed_call_logs_its_error_code() -> None:
    stream = capture()
    with pytest.raises(YtIntelError), tool_call("preview_playlist"):
        raise YtIntelError(ErrorCode.QUOTA_INSUFFICIENT)
    last = json.loads(stream.getvalue().splitlines()[-1])
    assert last["outcome"] == "QUOTA_INSUFFICIENT"


@pytest.mark.req("IF-COM-1")
def test_nothing_goes_to_stdout(capsys) -> None:
    configure_logging("DEBUG")
    logging.getLogger("ytintel.test").warning("hello")
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "hello" in captured.err
