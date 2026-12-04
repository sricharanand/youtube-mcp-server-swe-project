"""YouTubeProvider over the real Data API v3 (IF-SW-6, AUTH-5, C-1).

Every request goes through _execute(), which records its cost (IF-SW-7), retries reads on
5xx (QA-REL-1) and maps failures to our codes (AUTH-8).

- Public reads use the API key (AUTH-5). `mine=true` reads and the writes use the user's
  sign-in, asked from `auth` only when needed.
- Two write methods, both creating. Nothing here updates or deletes (SAFE-1, BR-5).
- cacheable=False neither reads nor writes the cache (DATA-2, DATA-3).
"""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from typing import Any, Protocol

import google_auth_httplib2
import httplib2
from googleapiclient.discovery import build

from ytintel.adapters.youtube import mapping
from ytintel.adapters.youtube.error_map import classify
from ytintel.adapters.youtube.retry import with_retries
from ytintel.domain import cost_model
from ytintel.domain.errors import ErrorCode, YtIntelError
from ytintel.domain.models import (
    ActivityItem,
    Channel,
    ChannelId,
    LedgerEntry,
    PlaylistId,
    Scope,
    Subscription,
    Video,
    VideoCategory,
    VideoId,
)
from ytintel.observability.context import NO_TOOL, current_call, report_truncated
from ytintel.ports.cache import MetadataCache
from ytintel.ports.clock import Clock
from ytintel.ports.quota import QuotaLedger

PAGE_SIZE = cost_model.PAGE_SIZE
HTTP_TIMEOUT_SECONDS = 30

Json = dict[str, Any]
# Called with (method, response) after each successful request; used by the fixture recorder.
ResponseHook = Callable[[str, Json], None]


class UserAuth(Protocol):
    def credentials_for(self, scope: Scope) -> Any:
        """Fresh google credentials that include `scope`, or YtIntelError."""
        ...

    def invalidate(self) -> None:
        """Forget a sign-in that Google rejected (AUTH-4)."""
        ...


def default_http(credentials: Any | None) -> Any:
    # httplib2 verifies certificates by default and we never turn that off (IF-COM-2).
    http = httplib2.Http(timeout=HTTP_TIMEOUT_SECONDS)
    if credentials is None:
        return http
    return google_auth_httplib2.AuthorizedHttp(credentials, http=http)


class GoogleYouTubeProvider:
    def __init__(
        self,
        *,
        api_key: Callable[[], str],
        auth: UserAuth,
        ledger: QuotaLedger,
        clock: Clock,
        cache: MetadataCache | None = None,
        http_factory: Callable[[Any | None], Any] = default_http,
        sleep: Callable[[float], None] = time.sleep,
        on_response: ResponseHook | None = None,
    ) -> None:
        self._api_key = api_key
        self._auth = auth
        self._ledger = ledger
        self._clock = clock
        self._cache = cache
        self._http_factory = http_factory
        self._sleep = sleep
        self._on_response = on_response

    # ----------------------------------------------------------- plumbing

    def _public(self) -> Any:
        # A new client per request: httplib2 objects must not be shared between threads.
        return build(
            "youtube",
            "v3",
            http=self._http_factory(None),
            developerKey=self._api_key(),
            cache_discovery=False,
            static_discovery=True,
        )

    def _as_user(self, scope: Scope = Scope.READONLY) -> Any:
        credentials = self._auth.credentials_for(scope)
        return build(
            "youtube",
            "v3",
            http=self._http_factory(credentials),
            cache_discovery=False,
            static_discovery=True,
        )

    def _record(self, method: str, ok: bool) -> None:
        bucket, cost = cost_model.METHOD_COSTS[method]
        call = current_call()
        if call:
            if method == "search.list":
                call.searches += cost
            else:
                call.units += cost
        self._ledger.record(
            LedgerEntry(
                at=self._clock.now(),
                tool=call.tool if call else NO_TOOL,
                method=method,
                bucket=bucket,
                cost=cost,
                outcome="ok" if ok else "error",
            ),
            call.reservation if call else None,
        )

    def _execute(self, method: str, request: Any, *, write: bool = False) -> Json:
        def attempt() -> Json:
            try:
                response: Json = request.execute(num_retries=0)
            except Exception:
                self._record(method, ok=False)  # a failed request is still charged
                raise
            self._record(method, ok=True)
            return response

        def retryable(exc: Exception) -> bool:
            failure = classify(exc)
            return failure is not None and failure.retryable

        try:
            response = attempt() if write else with_retries(attempt, retryable, self._sleep)
        except Exception as exc:
            failure = classify(exc)
            if failure is None:
                raise
            error = failure.error
            if error.code is ErrorCode.AUTH_REQUIRED:
                self._auth.invalidate()
            elif error.code is ErrorCode.QUOTA_EXCEEDED:
                reset = self._ledger.usage(self._clock.now()).resets_at
                error.details["reset_at"] = reset.strftime("%Y-%m-%dT%H:%M:%SZ")
            raise error from None  # Google's text holds the URL with the API key (SEC-6)
        if self._on_response:
            self._on_response(method, response)
        return response

    def _pages(
        self,
        method: str,
        collection: Callable[[], Any],
        max_pages: int,
        *,
        read: str | None = None,
        **params: Any,
    ) -> list[Json]:
        """Up to max_pages pages. If a next page is still offered after the last one read,
        `read` (the port method's name) is reported as truncated (FR-4.6)."""
        items: list[Json] = []
        token: str | None = None
        for _ in range(max_pages):
            if token:
                params["pageToken"] = token
            response = self._execute(method, collection().list(maxResults=PAGE_SIZE, **params))
            items.extend(response.get("items", []))
            token = response.get("nextPageToken")
            if not token:
                break
        if token and read:
            report_truncated(read)
        return items

    # ----------------------------------------------------------- public reads (API key)

    def search_videos(
        self,
        query: str,
        *,
        max_results: int = 50,
        channel_id: ChannelId | None = None,
        language: str | None = None,
    ) -> list[VideoId]:
        # Spike S4: YouTube accepts q="" and answers with 50 arbitrary videos, so a query
        # builder that produced nothing would spend a search from the daily 100 and get
        # noise back. Refuse before the call instead (FR-1.2, AUTH-7).
        if not query.strip():
            raise YtIntelError(ErrorCode.INVALID_INPUT, case="empty_query")
        params: Json = {
            "part": "id",
            "type": "video",
            "q": query,
            "maxResults": min(max_results, PAGE_SIZE),
            "fields": "items(id/videoId)",
        }
        if channel_id:
            params["channelId"] = channel_id
        if language:
            params["relevanceLanguage"] = language.split("-")[0].lower()
        response = self._execute("search.list", self._public().search().list(**params))
        found = (i.get("id", {}).get("videoId") for i in response.get("items", []))
        return [VideoId(v) for v in dict.fromkeys(found) if v]

    def search_channels(self, query: str, *, max_results: int = 50) -> list[ChannelId]:
        if not query.strip():  # as in search_videos: an empty q is accepted and costs a search
            raise YtIntelError(ErrorCode.INVALID_INPUT, case="empty_query")
        request = (
            self._public()
            .search()
            .list(
                part="id",
                type="channel",
                q=query,
                maxResults=min(max_results, PAGE_SIZE),
                fields="items(id/channelId)",
            )
        )
        response = self._execute("search.list", request)
        found = (i.get("id", {}).get("channelId") for i in response.get("items", []))
        return [ChannelId(c) for c in dict.fromkeys(found) if c]

    def get_videos(self, ids: Sequence[VideoId], *, cacheable: bool = True) -> list[Video]:
        wanted = list(dict.fromkeys(ids))
        cache = self._cache if cacheable else None
        found: dict[VideoId, Video] = cache.get_videos(wanted, self._clock.now()) if cache else {}
        missing = [i for i in wanted if i not in found]
        fetched: list[Video] = []
        for start in range(0, len(missing), PAGE_SIZE):
            request = (
                self._public()
                .videos()
                .list(
                    part="snippet,contentDetails,status",
                    id=",".join(missing[start : start + PAGE_SIZE]),
                    fields=(
                        "items(id,snippet(title,description,tags,channelId,channelTitle,categoryId,"
                        "publishedAt,liveBroadcastContent,defaultLanguage,defaultAudioLanguage),"
                        "contentDetails(duration,contentRating),status/privacyStatus)"
                    ),
                )
            )
            response = self._execute("videos.list", request)
            fetched += [v for i in response.get("items", []) if (v := mapping.to_video(i))]
        if cache and fetched:
            cache.put_videos(fetched, self._clock.now())
        found.update({v.id: v for v in fetched})
        return [found[i] for i in wanted if i in found]

    def _list_channels(self, **params: Any) -> list[Json]:
        request = self._public().channels().list(**params)
        items: list[Json] = self._execute("channels.list", request).get("items", [])
        return items

    def get_channels(self, ids: Sequence[ChannelId], *, cacheable: bool = True) -> list[Channel]:
        wanted = list(dict.fromkeys(ids))
        cache = self._cache if cacheable else None
        found: dict[ChannelId, Channel] = (
            cache.get_channels(wanted, self._clock.now()) if cache else {}
        )
        missing = [i for i in wanted if i not in found]
        fetched: list[Channel] = []
        for start in range(0, len(missing), PAGE_SIZE):
            items = self._list_channels(
                part="snippet,statistics,brandingSettings,contentDetails",
                id=",".join(missing[start : start + PAGE_SIZE]),
                maxResults=PAGE_SIZE,
                fields=(
                    "items(id,snippet(title,description),statistics(subscriberCount,"
                    "hiddenSubscriberCount,videoCount),brandingSettings/channel/keywords,"
                    "contentDetails/relatedPlaylists/uploads)"
                ),
            )
            fetched += [c for i in items if (c := mapping.to_channel(i))]
        if cache and fetched:
            cache.put_channels(fetched, self._clock.now())
        found.update({c.id: c for c in fetched})
        return [found[i] for i in wanted if i in found]

    def resolve_handle(self, handle: str) -> ChannelId | None:
        items = self._list_channels(part="id", forHandle=handle, fields="items/id")
        return ChannelId(items[0]["id"]) if items else None

    def resolve_username(self, username: str) -> ChannelId | None:
        items = self._list_channels(part="id", forUsername=username, fields="items/id")
        return ChannelId(items[0]["id"]) if items else None

    def get_categories(self, region_code: str = "US") -> list[VideoCategory]:
        if self._cache:
            cached = self._cache.get_categories(region_code, self._clock.now())
            if cached is not None:
                return cached
        request = self._public().videoCategories().list(part="snippet", regionCode=region_code)
        response = self._execute("videoCategories.list", request)
        categories = [mapping.to_category(i) for i in response.get("items", [])]
        if self._cache:
            self._cache.put_categories(region_code, categories, self._clock.now())
        return categories

    # ----------------------------------------------------------- user reads (OAuth, readonly)
    # An account without a channel has no likes, playlists or subscriptions, so those reads
    # answer with an empty list. Nothing read here is cached.

    def _my_channel(self, part: str) -> Json | None:
        request = self._as_user().channels().list(part=part, mine=True)
        try:
            items = self._execute("channels.list", request).get("items", [])
        except YtIntelError as exc:
            if exc.code is ErrorCode.NO_CHANNEL:
                return None
            raise
        return items[0] if items else None

    def _user_pages(
        self,
        method: str,
        collection: Callable[[], Any],
        max_pages: int,
        *,
        read: str | None = None,
        **params: Any,
    ) -> list[Json]:
        try:
            return self._pages(method, collection, max_pages, read=read, **params)
        except YtIntelError as exc:
            if exc.code is ErrorCode.NO_CHANNEL:
                return []
            raise

    def my_channel_id(self) -> ChannelId | None:
        channel = self._my_channel("id")
        return ChannelId(channel["id"]) if channel else None

    def liked_videos(self) -> list[ActivityItem]:
        channel = self._my_channel("contentDetails")
        likes = (channel or {}).get("contentDetails", {}).get("relatedPlaylists", {}).get("likes")
        if not likes:
            return []
        return self._playlist_rows(PlaylistId(likes), cost_model.MAX_LIKED_PAGES, "liked_videos")

    def my_playlists(self) -> list[PlaylistId]:
        service = self._as_user()
        items = self._user_pages(
            "playlists.list",
            service.playlists,
            cost_model.MAX_PLAYLIST_PAGES,
            read="my_playlists",
            part="id",
            mine=True,
        )
        return [PlaylistId(i["id"]) for i in items]

    def _playlist_rows(
        self, playlist_id: PlaylistId, max_pages: int, read: str
    ) -> list[ActivityItem]:
        service = self._as_user()
        items = self._user_pages(
            "playlistItems.list",
            service.playlistItems,
            max_pages,
            read=read,
            part="snippet",
            playlistId=playlist_id,
        )
        return [a for i in items if (a := mapping.to_activity(i))]

    def playlist_items(self, playlist_id: PlaylistId) -> list[ActivityItem]:
        return self._playlist_rows(playlist_id, cost_model.MAX_PAGES_PER_PLAYLIST, "playlist_items")

    def subscriptions(self) -> list[Subscription]:
        service = self._as_user()
        items = self._user_pages(
            "subscriptions.list",
            service.subscriptions,
            cost_model.MAX_SUBSCRIPTION_PAGES,
            read="subscriptions",
            part="snippet",
            mine=True,
        )
        return [s for i in items if (s := mapping.to_subscription(i))]

    # ----------------------------------------------------------- writes (OAuth, force-ssl)

    def insert_playlist(self, title: str, description: str) -> PlaylistId:
        request = (
            self._as_user(Scope.FORCE_SSL)
            .playlists()
            .insert(
                part="snippet,status",
                body={
                    "snippet": {"title": title, "description": description},
                    "status": {"privacyStatus": "private"},  # SAFE-2: no way to change this
                },
            )
        )
        return PlaylistId(self._execute("playlists.insert", request, write=True)["id"])

    def insert_playlist_item(
        self, playlist_id: PlaylistId, video_id: VideoId, position: int
    ) -> None:
        request = (
            self._as_user(Scope.FORCE_SSL)
            .playlistItems()
            .insert(
                part="snippet",
                body={
                    "snippet": {
                        "playlistId": playlist_id,
                        "position": position,
                        "resourceId": {"kind": "youtube#video", "videoId": video_id},
                    }
                },
            )
        )
        self._execute("playlistItems.insert", request, write=True)
