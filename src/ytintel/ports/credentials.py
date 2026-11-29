"""CredentialStore: the user's OAuth grant, kept in the OS keyring (SEC-1)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol

from ytintel.domain.models import Scope


@dataclass(frozen=True, slots=True)
class OAuthGrant:
    """Secret. Token fields are hidden from repr so a stray log line can't leak them (SEC-6)."""

    refresh_token: str = field(repr=False)
    access_token: str | None = field(repr=False)
    access_token_expires_at: datetime | None
    scopes: frozenset[Scope]  # the scopes Google actually granted (AUTH-3)


class CredentialStore(Protocol):
    def load(self) -> OAuthGrant | None:
        """None if the user has never signed in or has signed out."""
        ...

    def save(self, grant: OAuthGrant) -> None:
        """Replace any stored grant (AUTH-2)."""
        ...

    def delete(self) -> None:
        """Remove the stored grant. Revoking it with Google first is the caller's job (LEG-4)."""
        ...
