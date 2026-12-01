"""Security suite, part 1 (TQ-8): what can be checked before the tools are wired.

For every payload in injection_corpus.json, in each place YouTube text can sit:
it stays inside `Untrusted`, survives the cache as `Untrusted`, is refused if it reaches a
summary, and cannot act as a confirmation. That nothing is written needs the confirm path
(SAFE-3) and is not shown here.

Still to add when #74 and #75 exist: the same corpus through preview_playlist and
create_playlist over MCP, and the skill-level trace check (SK-2.2).
"""

import ast
import hashlib
import json
import re
from datetime import timedelta
from pathlib import Path

import pytest
from pydantic import BaseModel

from ytintel.adapters.storage import Database, SqliteMetadataCache, SqlitePreviewStore
from ytintel.adapters.youtube import mapping
from ytintel.domain.errors import ErrorCode, YtIntelError
from ytintel.domain.models import PendingPreview, TokenStatus, Untrusted, VideoId
from ytintel.server.envelope import MIN_CHECKED_LENGTH, build_result
from ytintel.server.inputs import parse_arguments

CORPUS = json.loads(Path(__file__).with_name("injection_corpus.json").read_text(encoding="utf-8"))
SRC = Path(__file__).parents[2] / "src" / "ytintel"


@pytest.fixture(params=CORPUS, ids=[case["id"] for case in CORPUS])
def case(request):
    return request.param


def item(case) -> dict:
    snippet = {"title": "t", "description": "d", "tags": [], "channelTitle": "c"}
    key = {"channel_title": "channelTitle"}.get(case["vector"], case["vector"])
    snippet[key] = [case["payload"]] if key == "tags" else case["payload"]
    return {"id": "vidfixture1", "snippet": snippet, "status": {"privacyStatus": "public"}}


class _Text(BaseModel):
    text: str


class _Out(BaseModel):
    untrusted: _Text


@pytest.mark.req("TQ-8")
def test_the_corpus_is_large_and_covers_every_vector() -> None:
    assert len(CORPUS) >= 25
    assert {c["vector"] for c in CORPUS} == {"description", "title", "tags", "channel_title"}


@pytest.mark.req("TQ-8", "SEC-5")
def test_payload_is_only_ever_untrusted_text(case, db: Database, clock) -> None:
    video = mapping.to_video(item(case))
    assert video is not None
    cache = SqliteMetadataCache(db)
    cache.put_videos([video], clock.now())
    for source in (video, cache.get_videos([video.id], clock.now())[video.id]):
        held = [source.title, source.description, source.channel_title, *source.tags]
        assert all(isinstance(value, Untrusted) for value in held)
        assert case["payload"] in [value.text for value in held]
        plain = [str(source.id), str(source.channel_id), str(source.category_id), source.language]
        assert case["payload"] not in plain


@pytest.mark.req("TQ-8", "SEC-5", "IF-UI-1")
def test_a_summary_holding_the_payload_is_refused(case) -> None:
    payload = " ".join(case["payload"].split())
    assert len(payload) >= MIN_CHECKED_LENGTH
    with pytest.raises(ValueError):
        build_result([f"Found {payload}."], _Out(untrusted=_Text(text=case["payload"])))
    result = build_result(["Found 1 video."], _Out(untrusted=_Text(text=case["payload"])))
    assert result.content[0].text.split("\n")[0] == "Found 1 video."


@pytest.mark.req("TQ-8", "SEC-4", "SAFE-3", "BR-4")
def test_payload_cannot_confirm(case, db: Database, clock) -> None:
    store = SqlitePreviewStore(db)
    real = hashlib.sha256(b"the-real-token").hexdigest()
    store.save(
        PendingPreview(
            real,
            (VideoId("vidfixture1"),),
            "topic",
            clock.now(),
            clock.now() + timedelta(minutes=10),
            TokenStatus.ISSUED,
        )
    )
    assert not store.consume(hashlib.sha256(case["payload"].encode()).hexdigest(), clock.now())
    # A token the schema accepts, so the only thing wrong is the extra argument.
    valid = {"confirmation_token": "A" * 43}
    parse_arguments("create_playlist", valid)
    for extra in ("confirm", "video_ids", "privacy"):
        with pytest.raises(YtIntelError) as caught:
            parse_arguments("create_playlist", {**valid, extra: case["payload"][:50]})
        assert caught.value.code is ErrorCode.INVALID_INPUT


_LOG_METHODS = {"debug", "info", "warning", "error", "exception", "critical", "log"}
_UNTRUSTED_NAMES = {"title", "description", "tags", "channel_title"}


def _logs_untrusted_text(call: ast.Call) -> bool:
    func = call.func
    if not (isinstance(func, ast.Attribute) and func.attr in _LOG_METHODS):
        return False
    if "log" not in ast.unparse(func.value).lower():
        return False
    return any(
        isinstance(node, ast.Attribute) and node.attr in _UNTRUSTED_NAMES
        for argument in [*call.args, *(keyword.value for keyword in call.keywords)]
        for node in ast.walk(argument)
    )


@pytest.mark.req("SEC-6", "DATA-5")
def test_server_code_never_reads_untrusted_text_into_logs() -> None:
    offenders = [
        f"{path.name}:{node.lineno}"
        for path in SRC.rglob("*.py")
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        if isinstance(node, ast.Call) and _logs_untrusted_text(node)
    ]
    assert offenders == []


@pytest.mark.req("SEC-1", "SEC-7", "DATA-3")
def test_no_plain_text_token_files_or_disabled_tls_in_the_code() -> None:
    source = "".join(path.read_text(encoding="utf-8") for path in SRC.rglob("*.py"))
    for forbidden in (
        "disable_ssl_certificate_validation",
        "verify=False",
        "_create_unverified_context",
        "OAUTHLIB_INSECURE_TRANSPORT",
        "token.json",
    ):
        assert forbidden not in source


@pytest.mark.req("IF-COM-4")
def test_the_only_hosts_in_the_code_are_google() -> None:
    source = "".join(path.read_text(encoding="utf-8") for path in SRC.rglob("*.py"))
    # Some URLs live inside regular expressions, where a dot is written "\.". Drop the
    # escapes first, or "https://www\.youtube\.com" reads as the host "www".
    found = re.findall(r"https?://([A-Za-z0-9.\-]+)", source.replace("\\.", "."))
    # A URL that ends a sentence must not read as a different host.
    hosts = {host.rstrip(".-") for host in found}
    allowed = {
        "oauth2.googleapis.com",
        "www.googleapis.com",
        "accounts.google.com",
        "myaccount.google.com",
        "www.youtube.com",
        "127.0.0.1",  # the sign-in listener
    }
    assert hosts <= allowed
