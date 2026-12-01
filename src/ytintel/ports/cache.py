"""MetadataCache: public video, channel and category metadata for at most 24 hours (DATA-2).

Never stores items fetched only because they appear in the user's own activity (DATA-2, DATA-3).
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Protocol

from ytintel.domain.models import Channel, ChannelId, Video, VideoCategory, VideoId


class MetadataCache(Protocol):
    def get_videos(self, ids: Sequence[VideoId], now: datetime) -> dict[VideoId, Video]:
        """Fresh entries only (under 24 h old). Missing or stale IDs are left out."""
        ...

    def put_videos(self, videos: Sequence[Video], now: datetime) -> None: ...

    def get_channels(self, ids: Sequence[ChannelId], now: datetime) -> dict[ChannelId, Channel]: ...

    def put_channels(self, channels: Sequence[Channel], now: datetime) -> None: ...

    def get_categories(self, region_code: str, now: datetime) -> list[VideoCategory] | None:
        """None if not cached or stale."""
        ...

    def put_categories(
        self, region_code: str, categories: Sequence[VideoCategory], now: datetime
    ) -> None: ...

    def purge(self, now: datetime) -> int:
        """Delete entries that are no longer servable, i.e. stored over 24 hours ago.

        SRS 6.1 and DATA-2 cap cached metadata at 24 hours, and DATA-1 requires we keep
        only what 6.1 lists, for the times it states. LEG-2's 30 days is a ceiling for any
        stored copy of API data, not a retention target, and 24 hours is well inside it.
        Returns how many were deleted.
        """
        ...
