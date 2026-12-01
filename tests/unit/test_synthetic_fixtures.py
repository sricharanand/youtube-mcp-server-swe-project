"""The synthetic user fixture is well formed, stays in sync with its generator, and is fake."""

import importlib.util
import json
import re
from collections import Counter
from pathlib import Path

import pytest

from ytintel.adapters.youtube.fixture_provider import FixtureYouTubeProvider

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests/fixtures/users/synthetic_user.json"
SCRIPT = ROOT / "scripts/make_synthetic_fixtures.py"


def load_data() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


@pytest.mark.req("TQ-5", "SEC-8")
def test_committed_file_matches_the_generator() -> None:
    spec = importlib.util.spec_from_file_location("make_synthetic_fixtures", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert FIXTURE.read_text(encoding="utf-8") == module.render(), (
        "run scripts/make_synthetic_fixtures.py"
    )


@pytest.mark.req("TQ-5")
def test_provider_reads_the_user_as_described() -> None:
    provider = FixtureYouTubeProvider(load_data())
    liked = provider.liked_videos()
    assert len(liked) == 30
    assert len({item.video_id for item in liked}) == 30  # no video liked twice
    months = Counter(item.added_at.strftime("%Y-%m") for item in liked)
    assert len(months) == 6  # about six months of activity
    assert len(provider.my_playlists()) == 2
    assert len(provider.subscriptions()) == 3
    assert provider.my_channel_id() is not None


@pytest.mark.req("TQ-5", "FR-1.5", "FR-1.7", "FR-5.9")
def test_pool_has_the_awkward_cases_the_tests_need() -> None:
    videos = load_data()["videos"]
    assert any(not v["tags"] for v in videos)
    assert any(v.get("language") == "es" for v in videos)
    assert any(v.get("is_public") is False for v in videos)
    assert any(v.get("age_restricted") for v in videos)
    assert any(v.get("live_status") == "upcoming" for v in videos)


@pytest.mark.req("SEC-8")
def test_every_id_is_invented_and_well_formed() -> None:
    data = load_data()
    for video in data["videos"]:
        assert re.fullmatch(r"fx[0-9]{9}", video["id"])
    for channel in data["channels"]:
        assert re.fullmatch(r"UCfixture[0-9]{15}", channel["id"])
    assert "@" not in FIXTURE.read_text(encoding="utf-8")  # no email or handle


@pytest.mark.req("TQ-5")
def test_every_reference_points_at_a_video_in_the_pool() -> None:
    data = load_data()
    known = {v["id"] for v in data["videos"]}
    user = data["user"]
    referenced = (
        [item["video_id"] for item in user["liked"]]
        + [item["video_id"] for items in user["playlists"].values() for item in items]
        + [i for ids in data["searches"].values() for i in ids]
    )
    assert set(referenced) <= known
