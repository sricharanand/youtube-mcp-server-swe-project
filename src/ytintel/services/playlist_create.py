"""create_playlist: the only code path that writes to the user's YouTube account.

Every check runs before the first write (architecture section 5.2, ADR-0004):

1. Input shape                          server middleware (SEC-2, IF-SW-4)
2. Token issued, not expired/used/replaced  check_token()     -> CONFIRMATION_INVALID
3. Ask the user, if the client can         server handler (IF-UI-5, ADR-0005)
4. Write scope, one consent if missing     _ensure_write_scope  -> INSUFFICIENT_SCOPE
5. Quota for 1 + 50 + 50 * n units         _preflight_quota     -> QUOTA_INSUFFICIENT
6. The account has a channel              _ensure_channel      -> NO_CHANNEL
7. Consume the token atomically           _consume_token       -> CONFIRMATION_INVALID
8. Private playlist, videos in preview order, stop at the first failure, no retry
9. Report link, "k of n added" and the failed video

Steps 2 to 6 are read-only and leave the token valid, so a user can fix the cause (sign
in, wait for quota, create a channel) and confirm again (FR-5.7). In the 2026-07-28
protocol an elicitation retry also re-runs them, which is safe for the same reason.
Each step is its own function so tests can say "stopped at step k, 0 writes".
"""

from __future__ import annotations

import hashlib
import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime

from ytintel.domain import cost_model
from ytintel.domain.errors import ErrorCode, YtIntelError
from ytintel.domain.models import CreatedPlaylist, PendingPreview, TokenStatus, VideoId
from ytintel.ports.clock import Clock
from ytintel.ports.previews import PreviewStore
from ytintel.ports.quota import QuotaLedger
from ytintel.ports.youtube import YouTubeProvider
from ytintel.services.preflight import reserved

log = logging.getLogger(__name__)

TOOL = "create_playlist"
# Our own words only: nothing from YouTube or the AI client goes in (SEC-5).
DESCRIPTION = "Created by ytintel from a playlist preview you confirmed."
PLAYLIST_URL = "https://www.youtube.com/playlist?list="

WriteScopeCheck = Callable[[], None]
"""Raises AUTH_REQUIRED or INSUFFICIENT_SCOPE unless the user has granted write access.
Asks for consent once if it is missing (AUTH-2). Bound in ytintel.container."""


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _rejected(case: str) -> YtIntelError:
    # One answer for every case; the case is only for logs and tests (ADR-0004).
    return YtIntelError(ErrorCode.CONFIRMATION_INVALID, case=case)


# --------------------------------------------------------------------------- step 2


def check_token(token: str, previews: PreviewStore, now: datetime) -> PendingPreview:
    """Step 2: the preview this token was issued for, if it may still be created."""
    preview = previews.get(token_hash(token))
    if preview is None:
        raise _rejected("unknown")
    if preview.status is TokenStatus.USED:
        raise _rejected("used")
    if preview.status is TokenStatus.REPLACED:
        raise _rejected("replaced")
    # The store may still say ISSUED after the 10 minutes are up (SEC-4).
    if preview.status is TokenStatus.EXPIRED or now >= preview.expires_at:
        raise _rejected("expired")
    return preview


# --------------------------------------------------------------------------- steps 4 to 9


def create(
    preview: PendingPreview,
    title: str | None,
    *,
    provider: YouTubeProvider,
    ledger: QuotaLedger,
    previews: PreviewStore,
    clock: Clock,
    ensure_write_scope: WriteScopeCheck,
) -> CreatedPlaylist:
    """Steps 4 to 9, for a preview that passed check_token() and the user's confirmation."""
    _ensure_write_scope(ensure_write_scope)
    with _preflight_quota(preview, ledger, clock):
        _ensure_channel(provider)
        _consume_token(preview, previews, clock)
        return _write_playlist(preview, title, provider)


def _ensure_write_scope(check: WriteScopeCheck) -> None:
    """Step 4 (AUTH-2, AUTH-3)."""
    check()


@contextmanager
def _preflight_quota(preview: PendingPreview, ledger: QuotaLedger, clock: Clock) -> Iterator[None]:
    """Step 5: hold the worst case for the rest of the call, or QUOTA_INSUFFICIENT (FR-5.8)."""
    estimate = cost_model.create_playlist(len(preview.video_ids))
    with reserved(ledger, clock, estimate, TOOL):
        yield


def _ensure_channel(provider: YouTubeProvider) -> None:
    """Step 6: no channel, no playlist. The token stays valid for a retry (FR-5.7)."""
    if provider.my_channel_id() is None:
        raise YtIntelError(ErrorCode.NO_CHANNEL)


def _consume_token(preview: PendingPreview, previews: PreviewStore, clock: Clock) -> None:
    """Step 7: only the call that changes the row goes on (DATA-4 AC-2)."""
    if not previews.consume(preview.token_hash, clock.now()):
        raise _rejected("consumed_concurrently_or_expired")


def _write_playlist(
    preview: PendingPreview, title: str | None, provider: YouTubeProvider
) -> CreatedPlaylist:
    """Steps 8 and 9 (FR-5.5, SAFE-2, SAFE-4).

    The provider always creates the playlist private and never retries a write. If the
    playlist itself can't be created, that error goes to the user with 0 writes done.
    After that, the first failed item stops writing, and the result says what was added.
    """
    playlist_id = provider.insert_playlist(title or preview.default_title, DESCRIPTION)
    added: list[VideoId] = []
    failed: tuple[VideoId, ...] = ()
    for position, video_id in enumerate(preview.video_ids):
        try:
            provider.insert_playlist_item(playlist_id, video_id, position)
        except Exception as err:  # any failure stops writing; the user hears k of n
            log.warning(
                "Playlist item %d of %d failed: %s",
                position + 1,
                len(preview.video_ids),
                getattr(err, "code", type(err).__name__),
            )
            failed = (video_id,)
            break
        added.append(video_id)
    return CreatedPlaylist(
        playlist_id=playlist_id,
        url=PLAYLIST_URL + playlist_id,
        added=tuple(added),
        failed=failed,
        requested=len(preview.video_ids),
    )
