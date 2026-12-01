"""Composition root: the one place that picks an adapter for each port (ADR-0001).

Tools ask current() for their dependencies. It builds the real ones on first use, from
the settings, so importing the server never opens a database or reads a key (IF-COM-1).
Tests swap in fixtures with use_container().
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import NoReturn

from ytintel.adapters.clock import SystemClock
from ytintel.adapters.storage import (
    Database,
    SqliteMetadataCache,
    SqlitePreviewStore,
    SqliteQuotaLedger,
)
from ytintel.adapters.youtube.google_provider import GoogleYouTubeProvider
from ytintel.config import ConfigError, Settings, load_settings
from ytintel.domain.errors import ErrorCode, YtIntelError
from ytintel.domain.models import Scope
from ytintel.ports.clock import Clock
from ytintel.ports.previews import PreviewStore
from ytintel.ports.quota import QuotaLedger
from ytintel.ports.youtube import YouTubeProvider


def _no_write_access() -> None:
    raise YtIntelError(ErrorCode.AUTH_REQUIRED, case="no_write_access_configured")


@dataclass(frozen=True, slots=True)
class Container:
    provider: YouTubeProvider
    ledger: QuotaLedger
    previews: PreviewStore
    clock: Clock
    # create_playlist step 4: raises unless write access is granted, after asking once
    # (AUTH-2). The default refuses, so a container built without auth can never write.
    ensure_write_scope: Callable[[], None] = _no_write_access


class _SignInNotWired:
    """Stands in for GoogleAuth until #132 merges: anything needing the user's sign-in
    answers AUTH_REQUIRED, and public reads still work."""

    def credentials_for(self, scope: Scope) -> NoReturn:
        raise YtIntelError(ErrorCode.AUTH_REQUIRED, case="auth_not_wired")

    def invalidate(self) -> None:
        pass


def build_container(settings: Settings | None = None) -> Container:
    settings = settings or load_settings()
    if settings.provider != "google":
        # TODO (#29): build the FixtureYouTubeProvider from the recorded fixtures.
        raise ConfigError(
            "Fixture mode is not available in the server yet.",
            setting="provider",
            next_step="Unset YTINTEL_PROVIDER to use the Google provider.",
        )
    db = Database(settings.db_path)
    clock = SystemClock()
    ledger = SqliteQuotaLedger(db)
    auth = _SignInNotWired()  # TODO (#132): GoogleAuth(KeyringCredentialStore(), ...)
    provider = GoogleYouTubeProvider(
        api_key=settings.require_api_key,
        auth=auth,
        ledger=ledger,
        clock=clock,
        cache=SqliteMetadataCache(db),
    )

    def ensure_write_scope() -> None:
        auth.credentials_for(Scope.FORCE_SSL)

    return Container(
        provider=provider,
        ledger=ledger,
        previews=SqlitePreviewStore(db),
        clock=clock,
        ensure_write_scope=ensure_write_scope,
    )


_lock = threading.Lock()
_current: Container | None = None


def current() -> Container:
    global _current
    with _lock:
        if _current is None:
            _current = build_container()
        return _current


@contextmanager
def use_container(container: Container) -> Iterator[Container]:
    """For tests: every tool uses `container` inside the block."""
    global _current
    with _lock:
        previous, _current = _current, container
    try:
        yield container
    finally:
        with _lock:
            _current = previous


__all__ = ["Container", "build_container", "current", "use_container"]
