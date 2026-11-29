"""JSON logs on stderr, with secrets removed (QA-OBS-1, SEC-6, IF-COM-1).

- configure_logging(): one handler on the root logger, writing one JSON object per line to
  stderr. stdout belongs to JSON-RPC.
- tool_call(name): wraps one tool call and logs one line with tool, quota cost, latency and
  outcome. No arguments and no results are logged, so no personal data gets in.
- redaction: every line, traceback included, is scrubbed just before it is written.
  register_secret() adds exact values (API key, issued confirmation tokens) that no
  pattern could recognise.
"""

from __future__ import annotations

import json
import logging
import re
import sys
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import TextIO

from ytintel.observability.context import ToolCall, bind_call

REDACTED = "[redacted]"

# These libraries log authorization codes, tokens or request URLs (with the API key) at
# INFO or DEBUG ([[oauth-on-stdio-spike]]), so they stay at WARNING whatever our level is.
NOISY_LOGGERS = (
    "google_auth_oauthlib",
    "requests_oauthlib",
    "oauthlib",
    "google.auth",
    "google_auth_httplib2",
    "googleapiclient",
    "urllib3",
)

_FIELD_NAMES = (
    r"access_token|refresh_token|client_secret|confirmation_token|id_token|api[_-]?key"
    r"|developerKey|code_verifier"
)
_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"ya29\.[A-Za-z0-9_\-.]+"), REDACTED),  # Google access token
    (re.compile(r"\b1//[A-Za-z0-9_\-]+"), REDACTED),  # Google refresh token
    (re.compile(r"AIza[A-Za-z0-9_\-]{10,}"), REDACTED),  # API key
    (re.compile(r"GOCSPX-[A-Za-z0-9_\-]+"), REDACTED),  # OAuth client secret
    (re.compile(r"(?i)\bBearer\s+[A-Za-z0-9_\-.=/+]+"), f"Bearer {REDACTED}"),
    (re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(\.[A-Za-z0-9\-]+)+"), REDACTED),  # email
    # name=value, "name": "value", 'name': 'value'
    (
        re.compile(rf"(?i)\b({_FIELD_NAMES})(\\?[\"']?\s*[=:]\s*\\?[\"']?)[^\s\"'\\&,}}]+"),
        rf"\1\2{REDACTED}",
    ),
    # query parameters of redirect and request URLs
    (re.compile(r"([?&](?:code|key|token|state)=)[^\s&\"'\\]+"), rf"\1{REDACTED}"),
)

_MIN_SECRET_LENGTH = 8
_secrets: set[str] = set()
_secrets_lock = threading.Lock()


def register_secret(value: str) -> None:
    """Remove this exact text from every later log line."""
    if len(value) >= _MIN_SECRET_LENGTH:  # shorter strings would blank ordinary words
        with _secrets_lock:
            _secrets.add(value)


def redact(text: str) -> str:
    with _secrets_lock:
        known = sorted(_secrets, key=len, reverse=True)
    for value in known:
        text = text.replace(value, REDACTED)
    for pattern, replacement in _PATTERNS:
        text = pattern.sub(replacement, text)
    return text


# Extra fields a log call may attach with `extra=`. Anything else is ignored.
_EXTRA_FIELDS = ("tool", "searches", "units", "latency_ms", "outcome")


class JsonFormatter(logging.Formatter):
    """One redacted JSON object per record."""

    def format(self, record: logging.LogRecord) -> str:
        data: dict[str, object] = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": redact(record.getMessage()),
        }
        for name in _EXTRA_FIELDS:
            value = getattr(record, name, None)
            if value is not None:
                data[name] = redact(value) if isinstance(value, str) else value
        if record.exc_info:
            data["exception"] = redact(self.formatException(record.exc_info))
        return json.dumps(data, ensure_ascii=True)


def configure_logging(level: str = "INFO", stream: TextIO | None = None) -> None:
    """Send all logging to stderr as redacted JSON lines. Safe to call more than once.

    Call it after MCPServer() is created, because the SDK installs its own root handler.
    """
    handler = logging.StreamHandler(stream if stream is not None else sys.stderr)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    for old in list(root.handlers):
        root.removeHandler(old)
    root.addHandler(handler)
    root.setLevel(level)
    for name in NOISY_LOGGERS:
        logging.getLogger(name).setLevel(logging.WARNING)


_tool_log = logging.getLogger("ytintel.tools")


@contextmanager
def tool_call(name: str) -> Iterator[ToolCall]:
    """Track one tool call and log exactly one line when it ends (QA-OBS-1).

    A caller that turns a failure into a result sets `call.outcome` to the error code;
    an exception passing through is recorded here.
    """
    call = ToolCall(tool=name)
    started = time.perf_counter()
    try:
        with bind_call(call):
            yield call
    except BaseException as exc:
        if call.outcome == "ok":
            call.outcome = str(getattr(exc, "code", "INTERNAL_ERROR"))
        raise
    finally:
        _tool_log.info(
            "tool call",
            extra={
                "tool": call.tool,
                "searches": call.searches,
                "units": call.units,
                "latency_ms": round((time.perf_counter() - started) * 1000, 1),
                "outcome": call.outcome,
            },
        )
