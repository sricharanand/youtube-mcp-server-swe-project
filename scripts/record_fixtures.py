"""Record real API responses as scrubbed fixtures, within a quota budget (TQ-5, SEC-8).

Public data only: it uses the API key and never signs in, so no user data can be recorded.
Responses are scrubbed in memory; the raw ones are never written to disk.

    uv run python scripts/record_fixtures.py similar-videos --video VIDEO_ID \
        --budget-searches 3 --budget-units 10
    uv run python scripts/record_fixtures.py errors --budget-searches 0 --budget-units 5

It refuses to start if the scenario could cost more than the budget, or more than the
quota ledger says is left today. Review the diff before committing.

`errors` also feeds spikes S4 (#29) and S5 (#30): it prints the status and reason of
failing requests, and what the run really cost.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from scrub_fixtures import Scrubber

from ytintel.adapters.clock import SystemClock
from ytintel.adapters.storage import Database, SqliteQuotaLedger
from ytintel.adapters.youtube.google_provider import GoogleYouTubeProvider
from ytintel.config import load_settings
from ytintel.domain.errors import YtIntelError
from ytintel.domain.models import CostEstimate, Scope, VideoId
from ytintel.observability.logging import configure_logging, tool_call
from ytintel.services.preflight import reserved

OUTPUT = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "cassettes"


class NoSignIn:
    def credentials_for(self, scope: Scope) -> Any:
        raise RuntimeError("the recorder never signs in")

    def invalidate(self) -> None:
        pass


def _similar_videos(provider: GoogleYouTubeProvider, args: argparse.Namespace) -> None:
    seed = provider.get_videos([VideoId(args.video)])
    if not seed:
        print("That video is private, deleted or unknown.")
        return
    words = seed[0].title.text.split()[:5]
    queries = [" ".join(words), " ".join(t.text for t in seed[0].tags[:3]), " ".join(words[:3])]
    found: list[VideoId] = []
    for query in [q for q in queries if q]:
        found += provider.search_videos(query)
    provider.get_videos(found)


def _errors(provider: GoogleYouTubeProvider, args: argparse.Namespace) -> None:
    cases: dict[str, Callable[[], object]] = {
        "unknown video id": lambda: provider.get_videos([VideoId("xxxxxxxxxxx")]),
        "unknown handle": lambda: provider.resolve_handle("@no-such-handle-ytintel-zz"),
        "bad region code": lambda: provider.get_categories("ZZ"),
    }
    for name, call in cases.items():
        try:
            print(f"{name}: returned {call()!r}")
        except YtIntelError as exc:
            print(f"{name}: {exc}")


@dataclass(frozen=True)
class Scenario:
    worst_case: CostEstimate
    run: Callable[[GoogleYouTubeProvider, argparse.Namespace], None]


SCENARIOS = {
    "similar-videos": Scenario(CostEstimate(searches=3, units=4), _similar_videos),
    "errors": Scenario(CostEstimate(searches=0, units=3), _errors),
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("scenario", choices=sorted(SCENARIOS))
    parser.add_argument("--video", help="seed video ID for similar-videos")
    parser.add_argument("--budget-searches", type=int, required=True)
    parser.add_argument("--budget-units", type=int, required=True)
    args = parser.parse_args(argv)
    scenario = SCENARIOS[args.scenario]
    if args.scenario == "similar-videos" and not args.video:
        parser.error("similar-videos needs --video")
    cost = scenario.worst_case
    if cost.searches > args.budget_searches or cost.units > args.budget_units:
        print(f"Over budget: needs up to {cost.searches} searches and {cost.units} units.")
        return 1

    settings = load_settings()
    configure_logging("WARNING")
    clock = SystemClock()
    ledger = SqliteQuotaLedger(Database(settings.db_path))
    recorded: list[tuple[str, Any]] = []
    provider = GoogleYouTubeProvider(
        api_key=settings.require_api_key,
        auth=NoSignIn(),
        ledger=ledger,
        clock=clock,
        on_response=lambda method, response: recorded.append((method, response)),
    )
    try:
        with (
            tool_call("record_fixtures") as call,
            reserved(ledger, clock, cost, "record_fixtures"),
        ):
            scenario.run(provider, args)
    except YtIntelError as exc:
        print(f"Stopped: {exc} {exc.details}")
        return 1

    folder = OUTPUT / args.scenario
    folder.mkdir(parents=True, exist_ok=True)
    scrubber = Scrubber()
    for number, (method, response) in enumerate(recorded, start=1):
        text = json.dumps(scrubber.scrub(response), indent=2) + "\n"
        (folder / f"{number:02d}_{method}.json").write_text(text, encoding="utf-8")
    print(f"Saved {len(recorded)} response(s) to {folder}")
    print(f"Real cost of this run: {call.searches} searches, {call.units} units")
    return 0


if __name__ == "__main__":
    sys.exit(main())
