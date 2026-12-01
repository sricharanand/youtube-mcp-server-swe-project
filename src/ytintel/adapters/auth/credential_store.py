"""CredentialStore on the operating system's keyring (SEC-1).

Only the refresh token and the granted scopes are stored. The short-lived access token is
fetched again when needed, which also keeps the entry well inside the Windows Credential
Manager size limit.

There is no plain-text fallback: with no usable keyring, sign-in fails and says why.
"""

from __future__ import annotations

import json
import logging
from typing import Any

import keyring
from keyring.errors import KeyringError, PasswordDeleteError

from ytintel.domain.errors import ErrorCode, YtIntelError
from ytintel.domain.models import Scope
from ytintel.observability.logging import register_secret
from ytintel.ports.credentials import OAuthGrant

log = logging.getLogger(__name__)

SERVICE = "ytintel"
USERNAME = "oauth"


def _unavailable(exc: Exception) -> YtIntelError:
    log.error(
        "The OS credential store is not usable (%s). Sign-in needs Windows Credential "
        "Manager, macOS Keychain or a Linux Secret Service.",
        type(exc).__name__,
    )
    return YtIntelError(ErrorCode.INTERNAL_ERROR, case="keyring_unavailable")


class KeyringCredentialStore:
    def __init__(self, backend: Any = None) -> None:
        # `backend` is anything with get/set/delete_password; tests pass a fake.
        self._backend = backend if backend is not None else keyring

    def load(self) -> OAuthGrant | None:
        try:
            text = self._backend.get_password(SERVICE, USERNAME)
        except KeyringError as exc:
            raise _unavailable(exc) from None
        if text is None:
            return None
        try:
            data = json.loads(text)
            grant = OAuthGrant(
                refresh_token=data["refresh_token"],
                access_token=None,
                access_token_expires_at=None,
                scopes=frozenset(Scope(s) for s in data["scopes"]),
            )
        except (ValueError, KeyError, TypeError):
            log.warning("The stored sign-in is unreadable; treating it as signed out.")
            return None
        register_secret(grant.refresh_token)
        return grant

    def save(self, grant: OAuthGrant) -> None:
        register_secret(grant.refresh_token)
        data = {
            "refresh_token": grant.refresh_token,
            "scopes": sorted(s.value for s in grant.scopes),
        }
        try:
            self._backend.set_password(SERVICE, USERNAME, json.dumps(data))
        except KeyringError as exc:
            raise _unavailable(exc) from None

    def delete(self) -> None:
        try:
            self._backend.delete_password(SERVICE, USERNAME)
        except PasswordDeleteError:
            pass  # nothing stored
        except KeyringError as exc:
            raise _unavailable(exc) from None
