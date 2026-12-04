"""Turns failures into MCP error results (IF-SW-5, IF-UI-6, SEC-6).

- error_result(): builds an is_error CallToolResult with {code, message, next_step, details}
  in both channels. Don't use ToolError: it adds a prefix and drops structured data
  ([[mcp-sdk-v2-notes]] section 3).
- tool_boundary: decorator for every tool. YtIntelError -> its code. Anything else ->
  INTERNAL_ERROR, with the crash logged to stderr only (IF-COM-1) and nothing about it
  in the answer.
"""

import functools
import inspect
import json
import logging
import re
from collections.abc import Callable, Mapping
from typing import Any

from mcp.types import CallToolResult, TextContent

from ytintel.domain.errors import ErrorCode, YtIntelError
from ytintel.server.messages import MESSAGES

log = logging.getLogger(__name__)

# Only these keys may reach the user. Anything else a caller adds is dropped (SEC-6).
ALLOWED_DETAIL_KEYS = frozenset(
    {
        "field",
        "accepted",
        "limit",
        "reset_at",
        "requested",
        "remaining",
        "video_id",
        "channel_id",
        "sign_in_url",  # IF-UI-7: the consent link, when no browser can be opened
    }
)

# Second line of defence: drop values that look like an email, a Google OAuth token or an API key.
# An email needs text on both sides of "@", so our own "an @handle" wording still gets through.
_SECRET_PATTERN = re.compile(r"[^\s@]@[^\s@]|ya29\.|1//|AIza|Bearer\s", re.IGNORECASE)


def _safe_details(details: Mapping[str, object] | None) -> dict[str, object]:
    safe: dict[str, object] = {}
    for key, value in (details or {}).items():
        if key not in ALLOWED_DETAIL_KEYS:
            continue
        if not isinstance(value, (str, int, float, bool)):
            continue
        if isinstance(value, str) and _SECRET_PATTERN.search(value):
            continue
        safe[key] = value
    return safe


def error_result(code: ErrorCode, details: Mapping[str, object] | None = None) -> CallToolResult:
    """IF-UI-6: one sentence on what went wrong, one next step, no stack trace or secrets."""
    text = MESSAGES[code]
    data: dict[str, Any] = {"code": str(code), "message": text.message, "next_step": text.next_step}
    safe = _safe_details(details)
    if safe:
        data["details"] = safe
    shown = f"{code}: {text.message} Next step: {text.next_step}."
    if safe:
        shown += f"\n{json.dumps(safe)}"
    return CallToolResult(
        is_error=True,
        content=[TextContent(type="text", text=shown)],
        structured_content=data,
    )


def _handle(tool_name: str, err: Exception) -> CallToolResult:
    if isinstance(err, YtIntelError):
        log.info("Tool %s failed: %s (case=%s)", tool_name, err.code, err.case)
        return error_result(err.code, err.details)
    # Crash details go to stderr via logging, never to the answer. Redaction of the
    # log line itself is the JSON logging filter's job (issue #54, SEC-6).
    log.error("Unexpected error in tool %s", tool_name, exc_info=err)
    return error_result(ErrorCode.INTERNAL_ERROR)


def tool_boundary(fn: Callable[..., Any]) -> Callable[..., Any]:
    """Wrap a tool so every failure becomes an error result. Put it under @mcp.tool()."""
    if inspect.iscoroutinefunction(fn):

        @functools.wraps(fn)
        async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
            try:
                return await fn(*args, **kwargs)
            except Exception as err:  # the boundary must catch everything
                return _handle(fn.__name__, err)

        return async_wrapper

    @functools.wraps(fn)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        try:
            return fn(*args, **kwargs)
        except Exception as err:  # the boundary must catch everything
            return _handle(fn.__name__, err)

    return wrapper
