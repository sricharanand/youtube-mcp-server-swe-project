"""Generate the synthetic user fixture: no real video, channel or person appears in it.

    python scripts/make_synthetic_fixtures.py          # write the JSON fixture
    python scripts/make_synthetic_fixtures.py --check  # exit 1 if the committed file is stale

The file is tests/fixtures/users/synthetic_user.json.

Everything is computed from fixed formulas, so the output is identical on every run and on
every machine. The format is the one FixtureYouTubeProvider reads (see its docstring).
IDs are invented: videos `fx` + 9 digits, channels `UCfixture` + 15 digits.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

DEFAULT_OUT = Path(__file__).resolve().parents[1] / "tests/fixtures/users/synthetic_user.json"

# topic, category id, channels that teach it, words used to build titles and tags
TOPICS: list[dict[str, Any]] = [
    {
        "name": "linear algebra",
        "category": "27",
        "channels": [1, 2],
        "parts": ["vectors", "matrices", "eigenvalues", "determinants", "projections", "bases"],
    },
    {
        "name": "operating systems",
        "category": "28",
        "channels": [3, 4],
        "parts": ["processes", "scheduling", "paging", "deadlocks", "file systems", "threads"],
    },
    {
        "name": "python programming",
        "category": "28",
        "channels": [5, 6],
        "parts": ["functions", "classes", "generators", "decorators", "testing", "packaging"],
    },
    {
        "name": "spanish grammar",
        "category": "27",
        "channels": [1, 5],
        "parts": ["verbs", "articles", "past tense", "subjunctive", "pronouns", "questions"],
    },
]
CHANNEL_COUNT = 6
NOISE_TITLES = ["pasta cooking basics", "speedrun highlights", "garden tour", "city walk"]
START = datetime(2026, 5, 1, 9, tzinfo=UTC)


def video_id(n: int) -> str:
    return f"fx{n:09d}"  # 11 characters


def channel_id(n: int) -> str:
    return f"UCfixture{n:015d}"  # 24 characters


def _channels() -> list[dict[str, Any]]:
    return [
        {
            "id": channel_id(n),
            "title": f"Sample Channel {n}",
            "description": f"Synthetic channel number {n} for tests.",
            "keywords": ["study", "lessons"],
            "subscriber_count": 1_000 * 10 ** (n % 4) + n,
            "video_count": 20 + n,
        }
        for n in range(1, CHANNEL_COUNT + 1)
    ]


def _videos() -> tuple[list[dict[str, Any]], dict[str, list[str]]]:
    videos: list[dict[str, Any]] = []
    searches: dict[str, list[str]] = {}
    n = 0
    for topic_index, topic in enumerate(TOPICS):
        ids: list[str] = []
        for part_index, part in enumerate(topic["parts"] * 2):  # 12 videos per topic
            n += 1
            owner = topic["channels"][part_index % 2]
            video: dict[str, Any] = {
                "id": video_id(n),
                "title": f"{topic['name'].title()} lecture {part_index + 1}: {part}",
                "description": f"A lesson on {part} in {topic['name']}. Synthetic text for tests.",
                "tags": [topic["name"], part, "lesson"],
                "channel_id": channel_id(owner),
                "channel_title": f"Sample Channel {owner}",
                "category_id": topic["category"],
                "duration_seconds": (6 + (n * 7) % 40) * 60 + (n * 13) % 60,
                "published_at": (START - timedelta(days=30 * (n % 12 + 1))).isoformat(),
                "language": "en",
            }
            if part_index == 3:
                video["tags"] = []  # FR-1.7: a video with no tags
            if topic_index == 3 and part_index % 4 == 0:
                video["language"] = "es"  # FR-5.9: a different language
            if part_index == 5 and topic_index == 0:
                video["is_public"] = False  # FR-1.5
            if part_index == 7 and topic_index == 1:
                video["age_restricted"] = True  # FR-1.5
            if part_index == 9 and topic_index == 2:
                video["live_status"] = "upcoming"  # FR-1.5
            videos.append(video)
            ids.append(video["id"])
        searches[topic["name"]] = ids
    for index, title in enumerate(NOISE_TITLES):  # unrelated videos for the ranking to reject
        n += 1
        videos.append(
            {
                "id": video_id(n),
                "title": f"{title.title()} {index + 1}",
                "description": "Unrelated synthetic video.",
                "tags": ["misc"],
                "channel_id": channel_id(6),
                "channel_title": "Sample Channel 6",
                "category_id": "22",
                "duration_seconds": (5 + index * 4) * 60,
                "published_at": (START - timedelta(days=15 * (index + 1))).isoformat(),
                "language": "en",
            }
        )
    return videos, searches


def _user(videos: list[dict[str, Any]]) -> dict[str, Any]:
    usable = [v["id"] for v in videos if v.get("is_public", True)]
    liked = [
        {
            "video_id": usable[(i * 5) % len(usable)],
            "added_at": (START + timedelta(days=i * 6, hours=i % 5)).isoformat(),
        }
        for i in range(30)  # about 30 likes over 6 months
    ]
    return {
        "channel_id": channel_id(900),
        "liked": liked,
        "playlists": {
            "PLfixture0000000001": [
                {"video_id": usable[i], "added_at": (START + timedelta(days=20 * i)).isoformat()}
                for i in range(4)
            ],
            "PLfixture0000000002": [
                {
                    "video_id": usable[10 + i],
                    "added_at": (START + timedelta(days=9 * i)).isoformat(),
                }
                for i in range(3)
            ],
        },
        "subscriptions": [
            {
                "channel_id": channel_id(n),
                "channel_title": f"Sample Channel {n}",
                "subscribed_at": (START + timedelta(days=25 * n)).isoformat(),
            }
            for n in (1, 3, 5)
        ],
    }


def build() -> dict[str, Any]:
    videos, searches = _videos()
    return {
        "videos": videos,
        "channels": _channels(),
        "categories": [
            {"id": "22", "title": "People & Blogs"},
            {"id": "27", "title": "Education"},
            {"id": "28", "title": "Science & Technology"},
        ],
        "searches": searches,
        "user": _user(videos),
    }


def render() -> str:
    return json.dumps(build(), indent=2, ensure_ascii=False) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--check", action="store_true", help="fail if the file is out of date")
    args = parser.parse_args()
    text = render()
    if args.check:
        current = args.out.read_text(encoding="utf-8") if args.out.exists() else ""
        if current != text:
            print(f"{args.out} is out of date; run scripts/make_synthetic_fixtures.py")
            return 1
        return 0
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(text, encoding="utf-8")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
