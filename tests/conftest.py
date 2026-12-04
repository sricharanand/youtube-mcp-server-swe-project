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


@pytest.fixture
def local_container(db: Database, clock: FakeClock):
    """Tools use a fixture provider and a temporary database, never the developer's real
    config or ~/.ytintel database."""
    from ytintel.adapters.storage import SqlitePreviewStore, SqliteQuotaLedger
    from ytintel.adapters.youtube.fixture_provider import FixtureYouTubeProvider
    from ytintel.container import Container, use_container

    ledger = SqliteQuotaLedger(db)
    deps = Container(
        provider=FixtureYouTubeProvider({}, ledger=ledger, clock=clock),
        ledger=ledger,
        previews=SqlitePreviewStore(db),
        clock=clock,
    )
    with use_container(deps):
        yield deps
