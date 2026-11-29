"""Google failures -> our error codes, by `reason` and not by HTTP status (AUTH-8, IF-SW-5).

Google's exception text contains the request URL, which carries the API key, so it is never
logged or chained: only the status and reason words leave this module.

Recorded against the live API on 2026-11-29 (spike S4, #29), and noted in
[[youtube-api-error-reasons]]:

- An unknown video, channel ID, handle or username is **not** an error. The item is left
  out of the response, so `videoNotFound` and friends below are defensive only.
- A wrong or missing API key gives 400 `badRequest`, not 401 or 403.
- A bad region code gives 400 `invalidRegionCode`.

TBD-12 is still partly open: `quotaExceeded` and the rate-limit reasons can't be provoked
without spending the day's 10,000 units, so those rows are still from the documentation.
Until one is seen for real, a 403 that isn't in the table stays INTERNAL_ERROR rather than
claiming a cause we haven't observed.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass

import httplib2
from google.auth import exceptions as google_auth_errors
from googleapiclient.errors import HttpError

from ytintel.domain.errors import ErrorCode, YtIntelError

log = logging.getLogger(__name__)

_BY_REASON: dict[str, ErrorCode] = {
    "quotaExceeded": ErrorCode.QUOTA_EXCEEDED,
    "youtubeSignupRequired": ErrorCode.NO_CHANNEL,
    "insufficientPermissions": ErrorCode.INSUFFICIENT_SCOPE,
    "ACCESS_TOKEN_SCOPE_INSUFFICIENT": ErrorCode.INSUFFICIENT_SCOPE,
    "authorizationRequired": ErrorCode.AUTH_REQUIRED,
    "authError": ErrorCode.AUTH_REQUIRED,
    "videoNotFound": ErrorCode.RESOURCE_UNAVAILABLE,
    "channelNotFound": ErrorCode.RESOURCE_UNAVAILABLE,
    "playlistNotFound": ErrorCode.RESOURCE_UNAVAILABLE,
}


@dataclass(frozen=True, slots=True)
class Failure:
    error: YtIntelError
    retryable: bool  # only ever acted on for reads (QA-REL-1, SAFE-4)


def _reason(err: HttpError) -> str:
    try:
        body = json.loads(err.content.decode("utf-8"))["error"]
        errors = body.get("errors") or body.get("details") or [{}]
        return str(errors[0].get("reason", ""))
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        return ""


def classify(exc: BaseException) -> Failure | None:
    """None if `exc` is not a Google or network failure (a bug, to be left alone)."""
    if isinstance(exc, HttpError):
        status = int(exc.resp.status)
        reason = _reason(exc)
        log.warning("YouTube API error: status=%s reason=%s", status, reason or "unknown")
        retryable = False
        code = _BY_REASON.get(reason)
        if code is None:
            if status >= 500:
                code, retryable = ErrorCode.UPSTREAM_ERROR, True
            elif status == 401:
                code = ErrorCode.AUTH_REQUIRED
            else:
                code = ErrorCode.INTERNAL_ERROR  # includes a 403 "forbidden": not quota
        return Failure(YtIntelError(code, case=reason or str(status)), retryable)
    if isinstance(exc, google_auth_errors.RefreshError):
        return Failure(YtIntelError(ErrorCode.AUTH_REQUIRED, case="refresh_failed"), False)
    if isinstance(exc, (OSError, httplib2.HttpLib2Error, google_auth_errors.TransportError)):
        log.warning("Could not reach YouTube: %s", type(exc).__name__)
        return Failure(YtIntelError(ErrorCode.UPSTREAM_ERROR, case="network"), True)
    return None
