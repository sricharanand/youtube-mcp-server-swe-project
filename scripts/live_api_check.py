"""Weekly smoke test against the real YouTube API, within a fixed budget (TQ-5, #94).

Read-only: it never calls a write method. It checks that the API still behaves the way our
fixtures say it does:
  1. search     FR-1 with a known seed video returns >= 5 results
  2. handle     a channel handle resolves to a channel ID
  3. categories the category list is not empty
  4. user data  liked videos, playlists and subscriptions can be read (needs a refresh token)
  5. drift      every field in our recorded responses is still in the live responses

Credentials come from the environment, never from the repo:
  YTINTEL_YOUTUBE_API_KEY       API key for the public reads
  YTINTEL_LIVE_CLIENT_ID        OAuth client ID  \\
  YTINTEL_LIVE_CLIENT_SECRET    OAuth client secret  } optional: without them step 4 is SKIPPED
  YTINTEL_LIVE_REFRESH_TOKEN    refresh token of the dedicated test account  /

Budget: at most MAX_UNITS units and MAX_SEARCHES searches. The run refuses to start if its
own worst case is above that, and the quota ledger stops it if it would go over.

    uv run python scripts/live_api_check.py --json report.json

Exit code: 0 all passed, 1 a check failed, 2 only drift was found.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials

from ytintel.adapters.clock import SystemClock
from ytintel.adapters.storage import Database, SqliteQuotaLedger
from ytintel.adapters.youtube.google_provider import GoogleYouTubeProvider
from ytintel.config import load_settings
from ytintel.domain.errors import YtIntelError
from ytintel.domain.models import CostEstimate, Scope, VideoId
from ytintel.observability.logging import configure_logging, tool_call
from ytintel.services.preflight import reserved

REPO = Path(__file__).resolve().parent.parent
CASSETTES = REPO / "tests" / "fixtures" / "cassettes"

MAX_UNITS = 1_000
MAX_SEARCHES = 10
# Worst case of everything below: 1 search; videos 2, channels 1, categories 1, and the user
# reads (liked: 1 + 4 pages, playlists 1, subscriptions 4) = 14 units. 40 leaves headroom.
WORST_CASE = CostEstimate(searches=1, units=40)

SEED_VIDEO = VideoId("kjBOesZCoqc")  # the seed our similar-videos cassette was recorded from
SEED_QUERY = "essence of linear algebra"
KNOWN_HANDLE = "@3blue1brown"
TOKEN_URI = "https://oauth2.googleapis.com/token"  # noqa: S105 - a public URL, not a secret


@dataclass
class Check:
    name: str
    status: str  # PASS, FAIL, SKIPPED or DRIFT
    detail: str


class CheckFailed(Exception):
    """A live check did not get what it expected."""


def expect(condition: bool, message: str) -> None:
    if not condition:
        raise CheckFailed(message)


class RefreshTokenAuth:
    """Signs in as the test account from a stored refresh token. Read-only scope only."""

    def __init__(self, client_id: str, client_secret: str, refresh_token: str) -> None:
        self._credentials = Credentials(
            token=None,
            refresh_token=refresh_token,
            token_uri=TOKEN_URI,
            client_id=client_id,
            client_secret=client_secret,
            scopes=[Scope.READONLY.value],
        )

    def credentials_for(self, scope: Scope) -> Any:
        if scope is not Scope.READONLY:
            raise RuntimeError("the live check is read-only and never asks for a write scope")
        if not self._credentials.valid:
            self._credentials.refresh(Request())
        return self._credentials

    def invalidate(self) -> None:
        pass


def paths(value: Any, prefix: str = "") -> set[str]:
    """Every key path in a JSON value, with lists flattened to '[]'."""
    found: set[str] = set()
    if isinstance(value, dict):
        for key, child in value.items():
            here = f"{prefix}.{key}" if prefix else str(key)
            found.add(here)
            found |= paths(child, here)
    elif isinstance(value, list):
        for child in value:
            found |= paths(child, f"{prefix}[]")
    return found


def recorded_paths() -> dict[str, set[str]]:
    """Key paths in our recorded responses, per API method (cassette name: NN_method.json)."""
    by_method: dict[str, set[str]] = {}
    for file in sorted(CASSETTES.glob("*/*.json")):
        method = file.stem.split("_", 1)[1]
        data = json.loads(file.read_text(encoding="utf-8"))
        by_method.setdefault(method, set()).update(paths(data))
    return by_method


def drift(live: list[tuple[str, Any]]) -> list[str]:
    """Paths we recorded that no live response of the same method had any more."""
    seen: dict[str, set[str]] = {}
    for method, response in live:
        seen.setdefault(method, set()).update(paths(response))
    missing: list[str] = []
    for method, expected in recorded_paths().items():
        if method not in seen:
            continue
        for path in sorted(expected - seen[method]):
            if not path.startswith("items[]") and path != "items":
                continue  # envelope fields such as etag or pageInfo may change freely
            missing.append(f"{method}: {path}")
    return missing


def run_check(name: str, body: Callable[[], str]) -> Check:
    try:
        return Check(name, "PASS", body())
    except CheckFailed as exc:
        return Check(name, "FAIL", str(exc))
    except YtIntelError as exc:
        return Check(name, "FAIL", f"{exc.code.value} {exc.details}")
    except Exception as exc:
        return Check(name, "FAIL", f"{type(exc).__name__}: {exc}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--json", type=Path, help="also write the report to this file")
    args = parser.parse_args(argv)

    expect(WORST_CASE.units <= MAX_UNITS and WORST_CASE.searches <= MAX_SEARCHES, "over budget")
    configure_logging("WARNING")
    # A throwaway data folder, so the run never touches a real ledger or sign-in.
    os.environ["YTINTEL_DATA_DIR"] = tempfile.mkdtemp(prefix="ytintel-live-")
    settings = load_settings()
    clock = SystemClock()
    ledger = SqliteQuotaLedger(Database(settings.db_path))
    live: list[tuple[str, Any]] = []

    client_id = os.environ.get("YTINTEL_LIVE_CLIENT_ID")
    client_secret = os.environ.get("YTINTEL_LIVE_CLIENT_SECRET")
    refresh_token = os.environ.get("YTINTEL_LIVE_REFRESH_TOKEN")
    have_user = bool(client_id and client_secret and refresh_token)

    class NoUser:
        def credentials_for(self, scope: Scope) -> Any:
            raise RuntimeError("no test account configured")

        def invalidate(self) -> None:
            pass

    auth: Any = (
        RefreshTokenAuth(client_id or "", client_secret or "", refresh_token or "")
        if have_user
        else NoUser()
    )
    provider = GoogleYouTubeProvider(
        api_key=settings.require_api_key,
        auth=auth,
        ledger=ledger,
        clock=clock,
        on_response=lambda method, response: live.append((method, response)),
    )

    def search() -> str:
        found = provider.search_videos(SEED_QUERY)
        expect(len(found) >= 5, f"search for the known seed returned {len(found)} (< 5) results")
        videos = provider.get_videos([SEED_VIDEO, *found[:10]], cacheable=False)
        expect(any(v.id == SEED_VIDEO for v in videos), "the known seed video is gone")
        return f"{len(found)} results, {len(videos)} videos read"

    def handle() -> str:
        channel = provider.resolve_handle(KNOWN_HANDLE)
        if channel is None or not channel.startswith("UC"):
            raise CheckFailed(f"{KNOWN_HANDLE} did not resolve")
        return f"{KNOWN_HANDLE} -> {channel[:6]}..."

    def categories() -> str:
        found = provider.get_categories("US")
        expect(len(found) >= 10, f"only {len(found)} categories")
        return f"{len(found)} categories"

    def user_data() -> str:
        liked = provider.liked_videos()
        playlists = provider.my_playlists()
        subs = provider.subscriptions()
        return f"{len(liked)} liked, {len(playlists)} playlists, {len(subs)} subscriptions"

    checks: list[Check] = []
    try:
        with (
            tool_call("live_api_check") as call,
            reserved(ledger, clock, WORST_CASE, "live_api_check"),
        ):
            checks.append(run_check("search", search))
            checks.append(run_check("handle", handle))
            checks.append(run_check("categories", categories))
            if have_user:
                checks.append(run_check("user data (read-only)", user_data))
            else:
                checks.append(Check("user data (read-only)", "SKIPPED", "no test account secrets"))
    except YtIntelError as exc:
        print(f"Stopped before any call: {exc} {exc.details}")
        return 1

    missing = drift(live)
    if missing:
        checks.append(
            Check(
                "drift",
                "DRIFT",
                f"{len(missing)} recorded field(s) missing: " + "; ".join(missing[:20]),
            )
        )
    else:
        checks.append(Check("drift", "PASS", "every recorded field is still returned"))

    report = {
        "checks": [asdict(c) for c in checks],
        "cost": {"searches": call.searches, "units": call.units},
        "budget": {"searches": MAX_SEARCHES, "units": MAX_UNITS},
    }
    for c in checks:
        print(f"{c.status:8} {c.name}: {c.detail}")
    print(f"Cost: {call.searches} searches, {call.units} units (budget {MAX_SEARCHES}/{MAX_UNITS})")
    if args.json:
        args.json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if (
        call.searches > MAX_SEARCHES
        or call.units > MAX_UNITS
        or any(c.status == "FAIL" for c in checks)
    ):
        return 1
    return 2 if any(c.status == "DRIFT" for c in checks) else 0


if __name__ == "__main__":
    sys.exit(main())
