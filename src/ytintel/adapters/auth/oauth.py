"""Sign-in, scope checks, refresh and sign-out (AUTH-1 to AUTH-4, IF-UI-7, LEG-4).

- No stored sign-in: open Google's consent page and ask for read-only access only (AUTH-1).
- Write access missing (stored or not): one request for read-only plus force-ssl; the
  answer replaces the stored token (AUTH-2). Installed apps have no incremental
  authorisation ([[youtube-oauth-installed-app]]).
- The scopes Google actually granted are checked every time (AUTH-3).
- A refresh that fails deletes the stored token and raises AUTH_REQUIRED with 0 data
  calls (AUTH-4). The next request starts a fresh sign-in.
- No browser: the error carries the sign-in link, and the listener keeps waiting for it in
  the background (IF-UI-7).

Open (#26): whether MCP clients give up on a tool call that waits for consent. If they do,
the no-browser path below is the shape to use for every sign-in.
"""

from __future__ import annotations

import http.client
import logging
import os
import threading
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC
from pathlib import Path
from typing import Any

from google.auth import exceptions as google_auth_errors
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

from ytintel.adapters.auth.loopback import LoopbackReceiver
from ytintel.domain.errors import ErrorCode, YtIntelError
from ytintel.domain.models import Scope
from ytintel.observability.logging import register_secret
from ytintel.ports.credentials import CredentialStore, OAuthGrant

log = logging.getLogger(__name__)

REVOKE_URL = "https://oauth2.googleapis.com/revoke"
TOKEN_URI = "https://oauth2.googleapis.com/token"  # noqa: S105 - a URL

# Without this, oauthlib raises when the user grants fewer scopes than asked; we want
# the grant so we can check it ourselves (AUTH-3). Set once at import, so no exchange
# mutates the environment while another thread is in one.
os.environ.setdefault("OAUTHLIB_RELAX_TOKEN_SCOPE", "1")


def _scopes(values: Iterable[str]) -> frozenset[Scope]:
    known = {s.value: s for s in Scope}
    return frozenset(known[v] for v in values if v in known)


@dataclass(frozen=True, eq=False)
class _PendingSignIn:
    """A sign-in started through a link, still waiting on the loopback listener."""

    url: str
    scopes: frozenset[Scope]
    done: threading.Event


def _covers(granted: frozenset[Scope], needed: Scope) -> bool:
    # force-ssl is read and write, so it also covers a read.
    return needed in granted or (needed is Scope.READONLY and Scope.FORCE_SSL in granted)


class GoogleAuth:
    def __init__(
        self,
        store: CredentialStore,
        client_secret_path: Callable[[], Path],
        *,
        receiver_factory: Callable[[], LoopbackReceiver] = LoopbackReceiver,
        open_browser: Callable[[str], bool] = webbrowser.open,
        flow_factory: Callable[..., Any] = InstalledAppFlow.from_client_secrets_file,
        refresh: Callable[[Credentials], None] | None = None,
    ) -> None:
        self._store = store
        self._client_secret_path = client_secret_path
        self._receiver_factory = receiver_factory
        self._open_browser = open_browser
        self._flow_factory = flow_factory
        self._refresh = refresh or (lambda creds: creds.refresh(Request()))
        self._cached: Credentials | None = None
        self._lock = threading.RLock()  # one sign-in or refresh at a time
        self._pending: _PendingSignIn | None = None  # at most one link sign-in in flight

    # ----------------------------------------------------------- what the provider uses

    def credentials_for(self, scope: Scope) -> Credentials:
        with self._lock:
            grant = self._store.load()
            lacks_write = scope is Scope.FORCE_SSL and (
                grant is None or Scope.FORCE_SSL not in grant.scopes
            )
            if lacks_write:
                # One request for both, even when nothing is stored yet (AUTH-2).
                grant = self.sign_in((Scope.READONLY, Scope.FORCE_SSL), had_grant=grant is not None)
            elif grant is None:
                grant = self.sign_in((Scope.READONLY,), had_grant=False)
            if not _covers(grant.scopes, scope):
                raise YtIntelError(ErrorCode.INSUFFICIENT_SCOPE, case="not_granted")
            return self._fresh(grant)

    def invalidate(self) -> None:
        with self._lock:
            self._cached = None
            self._store.delete()

    def _fresh(self, grant: OAuthGrant) -> Credentials:
        creds = self._cached
        if creds is None or creds.refresh_token != grant.refresh_token:
            flow = self._flow_factory(
                str(self._client_secret_path()), scopes=[s.value for s in grant.scopes]
            )
            config = flow.client_config
            register_secret(config.get("client_secret", ""))
            creds = Credentials(
                token=None,
                refresh_token=grant.refresh_token,
                token_uri=config.get("token_uri", TOKEN_URI),
                client_id=config["client_id"],
                client_secret=config.get("client_secret"),
                scopes=sorted(s.value for s in grant.scopes),
            )
        if not creds.valid:
            try:
                self._refresh(creds)
            except google_auth_errors.RefreshError:
                self.invalidate()
                raise YtIntelError(ErrorCode.AUTH_REQUIRED, case="refresh_failed") from None
            except google_auth_errors.TransportError:
                raise YtIntelError(ErrorCode.UPSTREAM_ERROR, case="network") from None
        register_secret(creds.token or "")
        self._cached = creds
        return creds

    # ----------------------------------------------------------- the consent flow

    def sign_in(self, scopes: tuple[Scope, ...], *, had_grant: bool = False) -> OAuthGrant:
        """Open Google's consent page, wait up to 5 minutes, store what was granted.

        If a link sign-in that covers these scopes is already waiting, hand back the
        same link instead of opening a second listener with a new state.
        """
        with self._lock:
            pending = self._pending
        if pending is not None and set(scopes) <= pending.scopes:
            raise YtIntelError(
                ErrorCode.AUTH_REQUIRED,
                case="no_browser",
                details={"sign_in_url": pending.url},
            )
        flow = self._flow_factory(str(self._client_secret_path()), scopes=[s.value for s in scopes])
        receiver = self._receiver_factory()
        try:
            flow.redirect_uri = receiver.redirect_uri
            url, state = flow.authorization_url(access_type="offline", prompt="consent")
            register_secret(state)
            try:
                opened = self._open_browser(url)
            except webbrowser.Error:
                opened = False
        except BaseException:
            receiver.close()
            raise
        if not opened:
            # Recorded before the thread starts, so the thread cannot finish and clear
            # a pending entry that is not there yet.
            entry = _PendingSignIn(url, frozenset(scopes), threading.Event())
            with self._lock:
                self._pending = entry
            threading.Thread(
                target=self._finish_quietly,
                args=(entry, flow, receiver, state, scopes),
                kwargs={"had_grant": had_grant},
                name="ytintel-sign-in",
                daemon=True,
            ).start()
            raise YtIntelError(
                ErrorCode.AUTH_REQUIRED, case="no_browser", details={"sign_in_url": url}
            )
        return self._finish(flow, receiver, state, scopes, had_grant=had_grant)

    def wait_for_pending(self) -> None:
        """Block until the link sign-in, if any, has finished (IF-UI-7).

        For a short-lived process such as `ytintel auth login`: the listener is a daemon
        thread, so exiting would close it before the user could use the link. The listener
        has its own deadline, so this returns.
        """
        with self._lock:
            pending = self._pending
        if pending is not None:
            pending.done.wait()

    def _finish_quietly(
        self,
        entry: _PendingSignIn,
        flow: Any,
        receiver: LoopbackReceiver,
        state: str,
        scopes: tuple[Scope, ...],
        *,
        had_grant: bool = False,
    ) -> None:
        try:
            self._finish(flow, receiver, state, scopes, had_grant=had_grant)
        except YtIntelError as exc:
            log.warning("Sign-in through the link did not finish: %s", exc)
        finally:
            with self._lock:
                # A later request for more access may have replaced this entry.
                if self._pending is entry:
                    self._pending = None
            entry.done.set()

    def _finish(
        self,
        flow: Any,
        receiver: LoopbackReceiver,
        state: str,
        scopes: tuple[Scope, ...],
        *,
        had_grant: bool = False,
    ) -> OAuthGrant:
        # Refusing to widen a sign-in we already hold is a scope problem; refusing to
        # sign in at all is not, even when write access was why we asked (AUTH-1, AUTH-2).
        refused = (
            ErrorCode.INSUFFICIENT_SCOPE
            if Scope.FORCE_SSL in scopes and had_grant
            else ErrorCode.AUTH_REQUIRED
        )
        params = receiver.wait()
        if params is None:
            raise YtIntelError(ErrorCode.AUTH_REQUIRED, case="timeout")
        if params.get("state") != state:
            raise YtIntelError(ErrorCode.AUTH_REQUIRED, case="state_mismatch")
        code = params.get("code")
        if not code:
            raise YtIntelError(refused, case="declined")
        register_secret(code)
        try:
            token = flow.fetch_token(code=code)
        except Exception as exc:  # the library raises many types; none may leak the code
            log.warning("Token exchange failed: %s", type(exc).__name__)
            raise YtIntelError(ErrorCode.AUTH_REQUIRED, case="exchange_failed") from None
        creds = flow.credentials
        # OAuth leaves `scope` out when it equals the request; present but empty is not that.
        raw = token.get("scope")
        if raw is None:
            raw = [s.value for s in scopes]
        granted = _scopes(raw.split() if isinstance(raw, str) else raw)
        if not creds.refresh_token:
            raise YtIntelError(ErrorCode.AUTH_REQUIRED, case="no_refresh_token")
        expiry = creds.expiry.replace(tzinfo=UTC) if creds.expiry else None
        grant = OAuthGrant(creds.refresh_token, creds.token, expiry, granted)
        register_secret(creds.refresh_token)
        register_secret(creds.token or "")
        if not granted:
            raise YtIntelError(refused, case="no_scopes")
        # This also runs on the background link thread, so the cache reset and the save
        # take the same lock the foreground path uses.
        with self._lock:
            self._cached = None
            self._store.save(grant)
        return grant


def revoke(token: str, opener: Callable[..., Any] = urllib.request.urlopen) -> bool:
    """Ask Google to revoke a token (LEG-4). False if the token could not be revoked."""
    request = urllib.request.Request(
        REVOKE_URL,
        data=urllib.parse.urlencode({"token": token}).encode("ascii"),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with opener(request, timeout=30) as response:
            return bool(response.status == 200)
    except (urllib.error.URLError, http.client.HTTPException, OSError):
        return False
