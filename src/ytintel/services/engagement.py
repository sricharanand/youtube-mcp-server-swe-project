"""analyse_engagement: the user's top channels and categories, trend and lengths (FR-4).

Order of work, every step before the next:

1. Fill in and check the periods (FR-4.5, SEC-2). A reversed period, or two periods that
   overlap, costs 0 API calls.
2. Reserve the worst case (AUTH-7), then read the liked list first. A user who has not
   signed in fails here with AUTH_REQUIRED, before any other data call (FR-4.1).
3. Read playlists and subscriptions. A playlist deleted between listing it and reading
   it is skipped, not a failure of the whole report.
4. Fetch only the videos added inside a period, with cacheable=False (DATA-2, DATA-3).
   Category names are fetched only when some video needs one.
5. Compute each period's metrics (pure functions in domain/engagement.py).
"""

from __future__ import annotations

from datetime import UTC

from ytintel.domain import cost_model, engagement
from ytintel.domain.errors import ErrorCode, YtIntelError
from ytintel.domain.models import (
    ActivityItem,
    CategoryId,
    EngagementMetrics,
    EngagementReport,
    Period,
)
from ytintel.ports.clock import Clock
from ytintel.ports.quota import QuotaLedger
from ytintel.ports.youtube import YouTubeProvider
from ytintel.services.preflight import reserved

TOOL = "analyse_engagement"
_LIKES_CAP = cost_model.PAGE_SIZE * cost_model.MAX_LIKED_PAGES  # 200
_SUBSCRIPTIONS_CAP = cost_model.PAGE_SIZE * cost_model.MAX_SUBSCRIPTION_PAGES  # 200
_PLAYLIST_ITEMS_CAP = cost_model.PAGE_SIZE * cost_model.MAX_PAGES_PER_PLAYLIST  # 50


def run(
    period: Period | None = None,
    compare_period: Period | None = None,
    *,
    provider: YouTubeProvider,
    ledger: QuotaLedger,
    clock: Clock,
) -> EngagementReport:
    """With no period, the last 12 calendar months. With only compare_period, that period
    is compared with the default one (FR-4.5).

    Limits the caller should pass on: the provider reads at most the 200 most recent likes
    and 200 subscriptions (cost_model caps), and subscriptions come in YouTube's own order.
    A heavy user's older periods can therefore be undercounted, and new_subscriptions per
    month is a sample for an account with more than 200 subscriptions. The report's
    limits_reached names every capped read that came back full.
    """
    current = period or engagement.default_period(clock.now().astimezone(UTC).date())
    engagement.check_periods(current, compare_period)

    with reserved(ledger, clock, cost_model.engagement(), TOOL):
        liked = provider.liked_videos()
        playlist_items: list[ActivityItem] = []
        playlists = provider.my_playlists()
        full_playlist = False
        for playlist in playlists[: cost_model.MAX_PLAYLISTS_READ]:
            try:
                items = provider.playlist_items(playlist)
            except YtIntelError as err:
                if err.code is not ErrorCode.RESOURCE_UNAVAILABLE:
                    raise
                continue  # deleted since my_playlists(): nothing of it to count
            full_playlist = full_playlist or len(items) >= _PLAYLIST_ITEMS_CAP
            playlist_items += items
        subscriptions = provider.subscriptions()

        wanted = [current] if compare_period is None else [current, compare_period]
        ids = sorted({i for p in wanted for i in engagement.video_ids_in(p, liked, playlist_items)})
        videos = {v.id: v for v in provider.get_videos(ids, cacheable=False)} if ids else {}
        categories: dict[CategoryId, str] = (
            {c.id: c.title for c in provider.get_categories()} if videos else {}
        )

    def metrics(of: Period) -> EngagementMetrics:
        return engagement.compute_metrics(
            of,
            liked=liked,
            playlist_items=playlist_items,
            subscriptions=subscriptions,
            videos=videos,
            categories=categories,
        )

    reached = {
        "likes": len(liked) >= _LIKES_CAP,
        "subscriptions": len(subscriptions) >= _SUBSCRIPTIONS_CAP,
        "playlists": len(playlists) > cost_model.MAX_PLAYLISTS_READ,
        "playlist_items": full_playlist,
    }
    return EngagementReport(
        current=metrics(current),
        comparison=None if compare_period is None else metrics(compare_period),
        limits_reached=tuple(name for name, hit in reached.items() if hit),
    )
