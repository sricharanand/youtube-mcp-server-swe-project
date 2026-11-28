"""Error catalogue: the 10 codes of SRS Table 4.6-A and the one exception that carries them.

Lives in domain/ so services/ and adapters/ can raise it without importing server/
(dependency rule, docs/architecture.md section 2). The user-facing wording is in
server/messages.py, not here.
"""

from collections.abc import Mapping
from enum import StrEnum


class ErrorCode(StrEnum):
    """SRS Table 4.6-A, in table order. Never rename or reuse a code (IF-SW-5)."""

    INVALID_INPUT = "INVALID_INPUT"
    RESOURCE_UNAVAILABLE = "RESOURCE_UNAVAILABLE"
    AUTH_REQUIRED = "AUTH_REQUIRED"
    INSUFFICIENT_SCOPE = "INSUFFICIENT_SCOPE"
    NO_CHANNEL = "NO_CHANNEL"
    QUOTA_INSUFFICIENT = "QUOTA_INSUFFICIENT"
    QUOTA_EXCEEDED = "QUOTA_EXCEEDED"
    CONFIRMATION_INVALID = "CONFIRMATION_INVALID"
    UPSTREAM_ERROR = "UPSTREAM_ERROR"
    INTERNAL_ERROR = "INTERNAL_ERROR"


class YtIntelError(Exception):
    """A failure the user should hear about, reported as an error result with `code`.

    - code: which row of Table 4.6-A applies.
    - case: optional sub-reason for logs and tests only, e.g. "expired" or "used" for
      CONFIRMATION_INVALID. Never shown to the user.
    - details: values the user needs, e.g. {"reset_at": "2026-11-27T08:00:00Z"}.
      Only allow-listed keys reach the result (server/errors.py). Never put tokens,
      keys or emails here (SEC-6).
    """

    def __init__(
        self,
        code: ErrorCode,
        case: str | None = None,
        details: Mapping[str, object] | None = None,
    ) -> None:
        # str(err) is only the code and case, so a stray log line can't leak details.
        super().__init__(f"{code}: {case}" if case else str(code))
        self.code = code
        self.case = case
        self.details: dict[str, object] = dict(details or {})
