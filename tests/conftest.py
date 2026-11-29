"""Shared fixtures: a clock tests can move, and a throwaway database."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from ytintel.adapters.storage import Database


class FakeClock:
    def __init__(self, now: datetime) -> None:
        self.current = now

    def now(self) -> datetime:
        return self.current

    def advance(self, **kwargs: float) -> None:
        self.current += timedelta(**kwargs)


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock(datetime(2026, 11, 28, 12, 0, tzinfo=UTC))


@pytest.fixture
def db(tmp_path: Path) -> Database:
    return Database(tmp_path / "data" / "ytintel.db")
