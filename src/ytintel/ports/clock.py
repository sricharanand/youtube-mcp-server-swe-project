"""Clock: injected so token expiry, cache age and the quota reset are testable (SEC-4, DATA-2)."""

from __future__ import annotations

from datetime import datetime
from typing import Protocol


class Clock(Protocol):
    def now(self) -> datetime:
        """The current time, timezone-aware UTC."""
        ...
