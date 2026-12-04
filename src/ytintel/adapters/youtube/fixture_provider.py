"""YouTubeProvider that answers from a JSON file, for tests and CI (TQ-5, C-6, SE-6).

It records every call, so tests can assert "0 API calls", "at most 3 searches" or "no
write happened", and it can be told to fail a chosen call. Given a ledger, it charges the
same costs as the real provider.

File format (all keys optional), see tests/fixtures/domain/basic.json:

    {"videos": [...], "channels": [...], "categories": [{"id", "title"}],
     "handles": {"@name": "UC..."}, "usernames": {"name": "UC..."},
     "searches": {"query": ["videoId"]}, "default_search": ["videoId"],
     "channel_searches": {"query": ["UC..."]}, "default_channel_search": ["UC..."],
     "user": {"channel_id": "UC..." | null, "liked": [{"video_id", "added_at"}],
              "playlists": {"PL...": [{"video_id", "added_at"}]},
              "subscriptions": [{"channel_id", "channel_title", "subscribed_at"}]}}
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

from ytintel.domain import cost_model
from ytintel.domain.errors import ErrorCode, YtIntelError
from ytintel.domain.models import (
    ActivityItem,
    CategoryId,
    Channel,
    ChannelId,
    LedgerEntry,
    PlaylistId,
    Subscription,
    Untrusted,
    Video,
    VideoCategory,
    VideoId,
)
from ytintel.observability.context import NO_TOOL, current_call, report_truncated
from ytintel.ports.clock import Clock
from ytintel.ports.quota import QuotaLedger

_METHODS = {
    "search_videos": "search.list",
    "search_channels": "search.list",
    "get_videos": "videos.list",
    "get_channels": "channels.list",
    "resolve_handle": "channels.list",
    "resolve_username": "channels.list",
    "get_categories": "videoCategories.list",
    "my_channel_id": "channels.list",
    "liked_videos": "playlistItems.list",
    "my_playlists": "playlists.list",
    "playlist_items": "playlistItems.list",
    "subscriptions": "subscriptions.list",
    "insert_playlist": "playlists.insert",
    "insert_playlist_item": "playlistItems.insert",
}
WRITE_METHODS = frozenset({"insert_playlist", "insert_playlist_item"})


def _video(data: dict[str, Any]) -> Video:
    return Video(
        id=VideoId(data["id"]),
        title=Untrusted(data.get("title", "")),
        description=Untrusted(data.get("description", "")),
        tags=tuple(Untrusted(t) for t in data.get("tags", [])),
        channel_id=ChannelId(data.get("channel_id", "")),
        channel_title=Untrusted(data.get("channel_title", "")),
        category_id=CategoryId(data.get("category_id", "27")),
        duration_seconds=data.get("duration_seconds", 600),
        published_at=datetime.fromisoformat(data.get("published_at", "2026-01-01T00:00:00+00:00")),
        language=data.get("language", "en"),
        is_public=data.get("is_public", True),
        age_restricted=data.get("age_restricted", False),
        live_status=data.get("live_status", "none"),
    )


def _channel(data: dict[str, Any]) -> Channel:
    return Channel(
        id=ChannelId(data["id"]),
        title=Untrusted(data.get("title", "")),
        description=Untrusted(data.get("description", "")),
        keywords=tuple(Untrusted(k) for k in data.get("keywords", [])),
        subscriber_count=data.get("subscriber_count", 1000),
        video_count=data.get("video_count", 10),
        uploads_playlist_id=PlaylistId(data.get("uploads_playlist_id", f"UU{data['id'][2:]}")),
    )


def _capped(rows: list[Any], pages: int, read: str) -> list[Any]:
    """Like the real provider: at most `pages` pages of PAGE_SIZE, reporting the rest."""
    cap = cost_model.PAGE_SIZE * pages
    if len(rows) > cap:
        report_truncated(read)
    return rows[:cap]


def _activity(rows: list[dict[str, str]]) -> list[ActivityItem]:
    return [
        ActivityItem(VideoId(r["video_id"]), datetime.fromisoformat(r["added_at"])) for r in rows
    ]


class FixtureYouTubeProvider:
    def __init__(
        self,
        data: dict[str, Any] | None = None,
        *,
        ledger: QuotaLedger | None = None,
        clock: Clock | None = None,
    ) -> None:
        data = data or {}
        self._data = data
        self._videos = {v["id"]: _video(v) for v in data.get("videos", [])}
        self._channels = {c["id"]: _channel(c) for c in data.get("channels", [])}
        self._user = data.get("user", {})
        self._ledger = ledger
        self._clock = clock
        self._failures: dict[tuple[str, int], ErrorCode] = {}
        self.calls: list[tuple[str, tuple[Any, ...]]] = []
        self.created: dict[PlaylistId, list[VideoId]] = {}

    @classmethod
    def from_file(
        cls, path: Path, *, ledger: QuotaLedger | None = None, clock: Clock | None = None
    ) -> FixtureYouTubeProvider:
        return cls(json.loads(path.read_text(encoding="utf-8")), ledger=ledger, clock=clock)

    # ----------------------------------------------------------- test controls

    def fail_on(self, method: str, nth: int, code: ErrorCode) -> None:
        """Make the nth call (from 1) of `method` raise `code`."""
        if method not in _METHODS:
            raise ValueError(f"unknown method {method}")
        self._failures[(method, nth)] = code

    def count(self, *methods: str) -> int:
        return sum(1 for name, _ in self.calls if name in methods)

    @property
    def write_count(self) -> int:
        return self.count(*WRITE_METHODS)

    def _call(self, method: str, *args: Any) -> None:
        self.calls.append((method, args))
        code = self._failures.get((method, self.count(method)))
        if self._ledger and self._clock:
            api_method = _METHODS[method]
            bucket, cost = cost_model.METHOD_COSTS[api_method]
            call = current_call()
            self._ledger.record(
                LedgerEntry(
                    self._clock.now(),
                    call.tool if call else NO_TOOL,
                    api_method,
                    bucket,
                    cost,
                    "error" if code else "ok",
                ),
                call.reservation if call else None,
            )
        if code:
            raise YtIntelError(code, case="fixture")

    # ----------------------------------------------------------- the port

    def search_videos(
        self,
        query: str,
        *,
        max_results: int = 50,
        channel_id: ChannelId | None = None,
        language: str | None = None,
    ) -> list[VideoId]:
        self._call("search_videos", query, channel_id, language)
        ids = self._data.get("searches", {}).get(query, self._data.get("default_search", []))
        if channel_id:
            ids = [i for i in ids if i in self._videos and self._videos[i].channel_id == channel_id]
        return [VideoId(i) for i in ids[:max_results]]

    def search_channels(self, query: str, *, max_results: int = 50) -> list[ChannelId]:
        self._call("search_channels", query)
        ids = self._data.get("channel_searches", {}).get(
            query, self._data.get("default_channel_search", [])
        )
        return [ChannelId(i) for i in ids[:max_results]]

    def get_videos(self, ids: Sequence[VideoId], *, cacheable: bool = True) -> list[Video]:
        self._call("get_videos", tuple(ids), cacheable)
        return [self._videos[i] for i in dict.fromkeys(ids) if i in self._videos]

    def get_channels(self, ids: Sequence[ChannelId], *, cacheable: bool = True) -> list[Channel]:
        self._call("get_channels", tuple(ids), cacheable)
        return [self._channels[i] for i in dict.fromkeys(ids) if i in self._channels]

    def resolve_handle(self, handle: str) -> ChannelId | None:
        self._call("resolve_handle", handle)
        found: ChannelId | None = self._data.get("handles", {}).get(handle)
        return found

    def resolve_username(self, username: str) -> ChannelId | None:
        self._call("resolve_username", username)
        found: ChannelId | None = self._data.get("usernames", {}).get(username)
        return found

    def get_categories(self, region_code: str = "US") -> list[VideoCategory]:
        self._call("get_categories", region_code)
        return [
            VideoCategory(CategoryId(c["id"]), c["title"]) for c in self._data.get("categories", [])
        ]

    def my_channel_id(self) -> ChannelId | None:
        self._call("my_channel_id")
        found: ChannelId | None = self._user.get("channel_id")
        return found

    def liked_videos(self) -> list[ActivityItem]:
        self._call("liked_videos")
        liked = self._user.get("liked", [])
        return _activity(_capped(liked, cost_model.MAX_LIKED_PAGES, "liked_videos"))

    def my_playlists(self) -> list[PlaylistId]:
        self._call("my_playlists")
        ids = list(self._user.get("playlists", {}))
        return [PlaylistId(p) for p in _capped(ids, cost_model.MAX_PLAYLIST_PAGES, "my_playlists")]

    def playlist_items(self, playlist_id: PlaylistId) -> list[ActivityItem]:
        self._call("playlist_items", playlist_id)
        rows = self._user.get("playlists", {}).get(playlist_id, [])
        return _activity(_capped(rows, cost_model.MAX_PAGES_PER_PLAYLIST, "playlist_items"))

    def subscriptions(self) -> list[Subscription]:
        self._call("subscriptions")
        return [
            Subscription(
                ChannelId(s["channel_id"]),
                Untrusted(s.get("channel_title", "")),
                datetime.fromisoformat(s["subscribed_at"]),
            )
            for s in _capped(
                self._user.get("subscriptions", []),
                cost_model.MAX_SUBSCRIPTION_PAGES,
                "subscriptions",
            )
        ]

    def insert_playlist(self, title: str, description: str) -> PlaylistId:
        self._call("insert_playlist", title, description)
        playlist_id = PlaylistId(f"PLfixture{len(self.created) + 1:04d}")
        self.created[playlist_id] = []
        return playlist_id

    def insert_playlist_item(
        self, playlist_id: PlaylistId, video_id: VideoId, position: int
    ) -> None:
        self._call("insert_playlist_item", playlist_id, video_id, position)
        self.created[playlist_id].insert(position, video_id)
