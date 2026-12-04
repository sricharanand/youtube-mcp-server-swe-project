"""User-facing wording for every error code (IF-UI-6, QA-USE-1).

next_step: copied word for word from SRS v1.1 Table 4.6-A, except INVALID_INPUT, whose
  table cell describes the step ("Names the accepted formats or limits") instead of
  giving the words.
message: one sentence saying what went wrong. The SRS doesn't give these. They are
  drafted here and recorded in docs/requirements-detail.md for team review.

Keep this file and docs/requirements-detail.md identical; tests compare against it.
Never put values in these strings. Values go in the result's `details` field.
"""

from typing import NamedTuple

from ytintel.domain.errors import ErrorCode


class ErrorText(NamedTuple):
    message: str
    next_step: str


MESSAGES: dict[ErrorCode, ErrorText] = {
    ErrorCode.INVALID_INPUT: ErrorText(
        "A parameter is missing, in the wrong format or outside its limits.",
        "Use the accepted formats or limits shown in the details",
    ),
    ErrorCode.RESOURCE_UNAVAILABLE: ErrorText(
        "The video or channel is private, deleted or could not be found.",
        "Try a different video or channel",
    ),
    ErrorCode.AUTH_REQUIRED: ErrorText(
        "You are not signed in, or your sign-in has expired or been revoked.",
        "Sign in again when the browser opens",
    ),
    ErrorCode.INSUFFICIENT_SCOPE: ErrorText(
        "Your Google sign-in does not allow the access this action needs.",
        "Confirm again and allow access",
    ),
    ErrorCode.NO_CHANNEL: ErrorText(
        "Your Google account has no YouTube channel, so a playlist cannot be created.",
        "Create a channel, then confirm again",
    ),
    ErrorCode.QUOTA_INSUFFICIENT: ErrorText(
        "This request needs more YouTube quota than is left today.",
        "Try after the reset time or ask for less",
    ),
    ErrorCode.QUOTA_EXCEEDED: ErrorText(
        "YouTube's daily quota for this project has run out.",
        "Try after the reset time",
    ),
    ErrorCode.CONFIRMATION_INVALID: ErrorText(
        "The confirmation has expired, was already used, was replaced by a newer preview,"
        " was declined or is unknown.",
        "Ask for a new preview",
    ),
    ErrorCode.UPSTREAM_ERROR: ErrorText(
        "YouTube kept failing with a server error after 3 attempts.",
        "Try again in a few minutes",
    ),
    ErrorCode.INTERNAL_ERROR: ErrorText(
        "Something unexpected went wrong inside the server.",
        "Try again later",
    ),
}
