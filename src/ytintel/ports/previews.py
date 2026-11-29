"""PreviewStore: pending playlist previews, keyed by token hash (SEC-4, BR-4, DATA-4)."""

from __future__ import annotations

from datetime import datetime
from typing import Protocol

from ytintel.domain.models import PendingPreview


class PreviewStore(Protocol):
    def save(self, preview: PendingPreview) -> None:
        """Store a new ISSUED preview and mark every older ISSUED preview REPLACED,
        in one transaction (BR-4)."""
        ...

    def get(self, token_hash: str) -> PendingPreview | None:
        """The preview for this hash, in whatever state it is, or None if unknown."""
        ...

    def consume(self, token_hash: str, now: datetime) -> bool:
        """Mark the preview USED only if it is ISSUED and not expired at `now`.

        One atomic update: True only if exactly one row changed, so two simultaneous
        calls with one token create one playlist (DATA-4 AC-2).
        """
        ...

    def purge(self, now: datetime) -> int:
        """Delete previews 24 hours after expiry or use (DATA-4). Returns how many."""
        ...
