"""Pending previews and the metadata cache on SQLite (IF-SW-8, DATA-1/2/4, SEC-4, LEG-2)."""

# ruff: noqa: S105 - planted fake secrets and our own loopback port

import hashlib
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path

import pytest

from ytintel.adapters.storage import (
    Database,
    SqliteMetadataCache,
    SqlitePreviewStore,
    SqliteQuotaLedger,
    housekeeping,
)
from ytintel.adapters.youtube.fixture_provider import FixtureYouTubeProvider
from ytintel.domain.models import PendingPreview, TokenStatus, VideoCategory, VideoId

BASIC = Path(__file__).parent.parent / "fixtures" / "domain" / "basic.json"


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def preview(token_hash: str, clock) -> PendingPreview:
    return PendingPreview(
        token_hash,
        (VideoId("vidfixture2"), VideoId("vidfixture1")),
        "linear algebra",
        clock.now(),
        clock.now() + timedelta(minutes=10),
        TokenStatus.ISSUED,
    )


@pytest.mark.req("SEC-4", "IF-SW-4")
def test_preview_keeps_order_and_is_single_use(db: Database, clock) -> None:
    store = SqlitePreviewStore(db)
    store.save(preview(digest("one"), clock))
    stored = store.get(digest("one"))
    assert stored is not None
    assert stored.video_ids == ("vidfixture2", "vidfixture1")
    assert store.consume(digest("one"), clock.now()) is True
    assert store.consume(digest("one"), clock.now()) is False
    assert store.get(digest("unknown")) is None


@pytest.mark.req("SEC-4")
@pytest.mark.parametrize(("minutes", "accepted"), [(9, True), (10, False), (11, False)])
def test_preview_expires_after_ten_minutes(db: Database, clock, minutes: int, accepted: bool):
    store = SqlitePreviewStore(db)
    store.save(preview(digest("one"), clock))
    clock.advance(minutes=minutes)
    assert store.consume(digest("one"), clock.now()) is accepted


@pytest.mark.req("BR-4")
def test_a_newer_preview_replaces_the_older_one(db: Database, clock) -> None:
    store = SqlitePreviewStore(db)
    store.save(preview(digest("old"), clock))
    store.save(preview(digest("new"), clock))
    old = store.get(digest("old"))
    assert old is not None and old.status is TokenStatus.REPLACED
    assert store.consume(digest("old"), clock.now()) is False
    assert store.consume(digest("new"), clock.now()) is True


@pytest.mark.req("DATA-4")
def test_simultaneous_confirmations_consume_once(db: Database, clock) -> None:
    store = SqlitePreviewStore(db)
    store.save(preview(digest("one"), clock))
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: store.consume(digest("one"), clock.now()), range(16)))
    assert results.count(True) == 1


@pytest.mark.req("DATA-4", "IF-SW-8")
def test_only_the_hash_is_on_disk_and_survives_a_restart(db: Database, clock) -> None:
    token = "raw-token-that-must-not-be-stored"
    SqlitePreviewStore(db).save(preview(digest(token), clock))
    assert SqlitePreviewStore(Database(db.path)).consume(digest(token), clock.now())
    on_disk = b"".join(f.read_bytes() for f in db.files() if f.exists())
    assert token.encode() not in on_disk


@pytest.mark.req("DATA-4")
def test_a_raw_token_is_refused(db: Database, clock) -> None:
    with pytest.raises(ValueError, match="SHA-256"):
        SqlitePreviewStore(db).save(preview("raw-token", clock))


@pytest.mark.req("DATA-4")
def test_previews_are_deleted_24_hours_after_use(db: Database, clock) -> None:
    store = SqlitePreviewStore(db)
    store.save(preview(digest("one"), clock))
    store.consume(digest("one"), clock.now())
    clock.advance(hours=23)
    assert store.purge(clock.now()) == 0
    clock.advance(hours=1)
    assert store.purge(clock.now()) == 1


@pytest.mark.req("DATA-2")
def test_cache_serves_for_less_than_24_hours(db: Database, clock) -> None:
    cache = SqliteMetadataCache(db)
    provider = FixtureYouTubeProvider.from_file(BASIC)
    videos = provider.get_videos([VideoId("vidfixture1")])
    channels = provider.get_channels([videos[0].channel_id])
    cache.put_videos(videos, clock.now())
    cache.put_channels(channels, clock.now())
    cache.put_categories("US", [VideoCategory("27", "Education")], clock.now())
    clock.advance(hours=23)
    assert cache.get_videos([videos[0].id], clock.now()) == {videos[0].id: videos[0]}
    assert cache.get_channels([channels[0].id], clock.now()) == {channels[0].id: channels[0]}
    assert cache.get_categories("US", clock.now()) == [VideoCategory("27", "Education")]
    clock.advance(hours=1)
    assert cache.get_videos([videos[0].id], clock.now()) == {}
    assert cache.get_categories("US", clock.now()) is None
    assert cache.purge(clock.now()) == 3


@pytest.mark.req("DATA-1", "IF-SW-8", "LEG-2")
def test_the_database_holds_only_the_listed_data(db: Database, clock) -> None:
    SqliteQuotaLedger(db)
    housekeeping(db, clock.now())
    conn = sqlite3.connect(db.path)
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    conn.close()
    assert tables == {
        "video_cache",
        "channel_cache",
        "category_cache",
        "quota_ledger",
        "quota_reservation",
        "pending_preview",
    }
    Database(db.path)  # migrating an up-to-date file is a no-op


@pytest.mark.req("IF-UI-5", "IF-SW-8")
def test_preview_keeps_its_total_duration(db: Database, clock) -> None:
    from dataclasses import replace

    store = SqlitePreviewStore(db)
    store.save(replace(preview(digest("timed"), clock), total_seconds=4_800))
    stored = store.get(digest("timed"))
    assert stored is not None
    assert stored.total_seconds == 4_800


@pytest.mark.req("IF-SW-8")
def test_a_database_from_before_migration_2_gains_the_total_column(tmp_path, clock) -> None:
    from ytintel.adapters.storage.db import MIGRATIONS

    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    conn.executescript(MIGRATIONS[0] + "PRAGMA user_version = 1;")
    conn.execute(
        "INSERT INTO pending_preview VALUES (?, '[]', 't', 0, 600, 'issued', NULL)",
        (digest("old"),),
    )
    conn.commit()
    conn.close()

    stored = SqlitePreviewStore(Database(path)).get(digest("old"))
    assert stored is not None
    assert stored.total_seconds == 0
