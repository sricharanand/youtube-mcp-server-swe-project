"""Remove anything personal from recorded API responses (SEC-8, TQ-5).

- etags are dropped.
- Channel and playlist IDs become synthetic ones, the same replacement everywhere.
- Channel names become "Fixture channel N"; custom URLs are dropped.
- Emails, links and @handles inside free text are replaced.

Usage:  uv run python scripts/scrub_fixtures.py [--check] [FOLDER]
Without --check it rewrites the JSON files in place. With --check it only reports files
that still hold an email address, and exits 1 if there are any.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(\.[A-Za-z0-9\-]+)+")
URL = re.compile(r"https?://\S+")
HANDLE = re.compile(r"(?<![\w@])@[A-Za-z0-9._\-]{3,30}")
CHANNEL_ID = re.compile(r"UC[A-Za-z0-9_\-]{22}")
PLAYLIST_ID = re.compile(r"(PL|UU|LL|FL)[A-Za-z0-9_\-]{16,}")

_DROP = {"etag", "customUrl"}
_NAMES = {"channelTitle", "videoOwnerChannelTitle"}


class Scrubber:
    """Keep one instance for a whole recording so replacements stay consistent."""

    def __init__(self) -> None:
        self._ids: dict[str, str] = {}
        self._names: dict[str, str] = {}

    def _id(self, real: str) -> str:
        if real.startswith(("UCfixture", "PLfixture")):
            return real  # already synthetic: scrubbing twice changes nothing
        if real not in self._ids:
            number = len(self._ids) + 1
            if real.startswith("UC"):
                self._ids[real] = f"UCfixture{number:015d}"
            else:
                self._ids[real] = f"PLfixture{number:09d}"
        return self._ids[real]

    def _name(self, real: str) -> str:
        if real.startswith("Fixture channel "):
            return real
        return self._names.setdefault(real, f"Fixture channel {len(self._names) + 1}")

    def text(self, value: str) -> str:
        value = EMAIL.sub("someone@fixture.invalid", value)
        value = URL.sub("https://fixture.invalid/link", value)
        value = HANDLE.sub("@fixture", value)
        value = CHANNEL_ID.sub(lambda m: self._id(m.group()), value)
        return PLAYLIST_ID.sub(lambda m: self._id(m.group()), value)

    def scrub(self, node: Any, *, channel: bool = False) -> Any:
        if isinstance(node, dict):
            is_channel = channel or node.get("kind") == "youtube#channel" or "statistics" in node
            result = {}
            for key, value in node.items():
                if key in _DROP:
                    continue
                if isinstance(value, str) and (key in _NAMES or (is_channel and key == "title")):
                    result[key] = self._name(value)
                else:
                    result[key] = self.scrub(value, channel=is_channel)
            return result
        if isinstance(node, list):
            return [self.scrub(item, channel=channel) for item in node]
        if isinstance(node, str):
            return self.text(node)
        return node


def real_emails(folder: Path) -> list[Path]:
    return [
        path
        for path in sorted(folder.rglob("*.json"))
        if any(
            not match.group().endswith("fixture.invalid")
            for match in EMAIL.finditer(path.read_text(encoding="utf-8"))
        )
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder", type=Path, nargs="?", default=Path("tests/fixtures"))
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.check:
        bad = real_emails(args.folder)
        for path in bad:
            print(f"{path}: holds an email address")
        print(f"scrub_fixtures: {len(bad)} problem(s)" if bad else "scrub_fixtures: OK")
        return 1 if bad else 0
    scrubber = Scrubber()
    for path in sorted((args.folder).rglob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        path.write_text(json.dumps(scrubber.scrub(data), indent=2) + "\n", encoding="utf-8")
    print("scrub_fixtures: done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
