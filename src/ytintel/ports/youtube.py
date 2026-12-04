"""YouTubeProvider: the only way any code reaches YouTube (C-6, SE-6, ADR-0001).

Implemented by GoogleYouTubeProvider (live) and FixtureYouTubeProvider (tests, TQ-5).
The adapter wraps every method with quota metering, caching, retry and error mapping, so
services never see Google JSON or HTTP errors. Caching applies only to public metadata and
is skipped when a caller passes cacheable=False (DATA-2, DATA-3).

Rules for implementers:
- Only the API methods of SRS 3.3 (IF-SW-6). Public reads use the API key (AUTH-5);
  methods marked "OAuth" use the user's sign-in.
- Exactly two write methods. There is no update or delete, and none may be added
  (SAFE-1, BR-5).
- Failures raise YtIntelError with a code from Table 4.6-A, never a Google exception.
- Missing or deleted items are left out of the result, not raised.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from ytintel.domain.models import (
    ActivityItem,
    Channel,
    ChannelId,
    PlaylistId,
    Subscription,
    Video,
    VideoCategory,
    VideoId,
)


class YouTubeProvider(Protocol):
    # ----------------------------------------------------------- public reads (API key)

    def search_videos(
        self,
        query: str,
        *,
        max_results: int = 50,
        channel_id: ChannelId | None = None,
        language: str | None = None,
    ) -> list[VideoId]:
        """search.list type=video. Costs 1 call from the search bucket."""
        ...

    def search_channels(self, query: str, *, max_results: int = 50) -> list[ChannelId]:
        """search.list type=channel. Costs 1 call from the search bucket."""
        ...

    def get_videos(self, ids: Sequence[VideoId], *, cacheable: bool = True) -> list[Video]:
        """videos.list, up to 50 IDs per call, 1 unit per call. Unknown IDs are left out.

        Pass cacheable=False for IDs taken from the user's own activity (FR-3, FR-4):
        the adapter then neither reads nor writes the cache for them (DATA-2, DATA-3).
        """
        ...

    def get_channels(self, ids: Sequence[ChannelId], *, cacheable: bool = True) -> list[Channel]:
        """channels.list by ID, up to 50 per call, 1 unit per call. Unknown IDs are left out.

        cacheable=False as for get_videos (DATA-2, DATA-3).
        """
        ...

    def resolve_handle(self, handle: str) -> ChannelId | None:
        """channels.list forHandle, 1 unit. None if no channel has this handle."""
        ...

    def resolve_username(self, username: str) -> ChannelId | None:
        """channels.list forUsername (legacy /user/ URLs), 1 unit. None if no such user."""
        ...

    def get_categories(self, region_code: str = "US") -> list[VideoCategory]:
        """videoCategories.list, 1 unit."""
        ...

    # ----------------------------------------------------------- user reads (OAuth, readonly)

    def my_channel_id(self) -> ChannelId | None:
        """channels.list mine=true, 1 unit. None if the account has no channel (FR-5.7)."""
        ...

    def liked_videos(self) -> list[ActivityItem]:
        """playlistItems.list on the user's liked-videos playlist, 1 unit per page.

        This and the 3 reads below stop at their cost_model page cap. When YouTube still
        offers a next page, the provider calls observability.context.report_truncated()
        with the method's name, so a caller can say the data is incomplete."""
        ...

    def my_playlists(self) -> list[PlaylistId]:
        """playlists.list mine=true, 1 unit per page."""
        ...

    def playlist_items(self, playlist_id: PlaylistId) -> list[ActivityItem]:
        """playlistItems.list, 1 unit per page."""
        ...

    def subscriptions(self) -> list[Subscription]:
        """subscriptions.list mine=true, 1 unit per page."""
        ...

    # ----------------------------------------------------------- writes (OAuth, force-ssl)

    def insert_playlist(self, title: str, description: str) -> PlaylistId:
        """playlists.insert with privacy 'private' (SAFE-2), 50 units. Never retried (SAFE-4)."""
        ...

    def insert_playlist_item(
        self, playlist_id: PlaylistId, video_id: VideoId, position: int
    ) -> None:
        """playlistItems.insert, 50 units. Never retried (SAFE-4)."""
        ...
