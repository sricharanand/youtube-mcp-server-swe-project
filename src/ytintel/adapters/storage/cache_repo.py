"""MetadataCache on SQLite: public metadata for at most 24 hours (DATA-1, DATA-2, LEG-2).

Rows are deleted once they are 24 hours old, the time SRS 6.1 allows, which is well inside
the 30-day limit of LEG-2. Which items may be cached is the provider's decision
(`cacheable=False` for the user's own activity, DATA-3).
"""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import Any

from ytintel.adapters.storage.db import Database, to_epoch
from ytintel.domain.models import (
    CategoryId,
    Channel,
    ChannelId,
    Untrusted,
    Video,
    VideoCategory,
    VideoId,
)

FRESH_FOR = timedelta(hours=24)
_TABLES = ("video_cache", "channel_cache", "category_cache")


def _video_to_json(video: Video) -> str:
    data = dataclasses.asdict(video)
    data["published_at"] = video.published_at.isoformat()
    return json.dumps(data)


def _video_from_json(text: str) -> Video:
    data: dict[str, Any] = json.loads(text)
    for name in ("title", "description", "channel_title"):
        data[name] = Untrusted(**data[name])
    data["tags"] = tuple(Untrusted(**t) for t in data["tags"])
    data["published_at"] = datetime.fromisoformat(data["published_at"])
    return Video(**data)


def _channel_to_json(channel: Channel) -> str:
    return json.dumps(dataclasses.asdict(channel))


def _channel_from_json(text: str) -> Channel:
    data: dict[str, Any] = json.loads(text)
    data["title"] = Untrusted(**data["title"])
    data["description"] = Untrusted(**data["description"])
    data["keywords"] = tuple(Untrusted(**k) for k in data["keywords"])
    return Channel(**data)


class SqliteMetadataCache:
    def __init__(self, db: Database) -> None:
        self._db = db

    def _fresh(self, table: str, ids: Sequence[str], now: datetime) -> dict[str, str]:
        if not ids:
            return {}
        unique = list(dict.fromkeys(ids))
        marks = ",".join("?" * len(unique))
        with self._db.connect() as conn:
            # `table` is one of our own constants; every value is a bound parameter.
            rows = conn.execute(
                f"SELECT id, payload FROM {table} WHERE stored_at > ? AND id IN ({marks})",  # noqa: S608
                (to_epoch(now - FRESH_FOR), *unique),
            ).fetchall()
        return dict(rows)

    def _put(self, table: str, rows: list[tuple[str, str]], now: datetime) -> None:
        if not rows:
            return
        stored = to_epoch(now)
        with self._db.transaction() as conn:
            conn.executemany(
                f"INSERT OR REPLACE INTO {table} VALUES (?, ?, ?)",  # noqa: S608
                [(key, payload, stored) for key, payload in rows],
            )

    def get_videos(self, ids: Sequence[VideoId], now: datetime) -> dict[VideoId, Video]:
        found = self._fresh("video_cache", ids, now)
        return {VideoId(k): _video_from_json(v) for k, v in found.items()}

    def put_videos(self, videos: Sequence[Video], now: datetime) -> None:
        self._put("video_cache", [(v.id, _video_to_json(v)) for v in videos], now)

    def get_channels(self, ids: Sequence[ChannelId], now: datetime) -> dict[ChannelId, Channel]:
        found = self._fresh("channel_cache", ids, now)
        return {ChannelId(k): _channel_from_json(v) for k, v in found.items()}

    def put_channels(self, channels: Sequence[Channel], now: datetime) -> None:
        self._put("channel_cache", [(c.id, _channel_to_json(c)) for c in channels], now)

    def get_categories(self, region_code: str, now: datetime) -> list[VideoCategory] | None:
        with self._db.connect() as conn:
            row = conn.execute(
                "SELECT payload FROM category_cache WHERE region = ? AND stored_at > ?",
                (region_code, to_epoch(now - FRESH_FOR)),
            ).fetchone()
        if row is None:
            return None
        return [VideoCategory(CategoryId(i), title) for i, title in json.loads(row[0])]

    def put_categories(
        self, region_code: str, categories: Sequence[VideoCategory], now: datetime
    ) -> None:
        payload = json.dumps([[c.id, c.title] for c in categories])
        self._put("category_cache", [(region_code, payload)], now)

    def purge(self, now: datetime) -> int:
        cutoff = to_epoch(now - FRESH_FOR)
        with self._db.transaction() as conn:
            return sum(
                conn.execute(f"DELETE FROM {t} WHERE stored_at <= ?", (cutoff,)).rowcount  # noqa: S608
                for t in _TABLES
            )
