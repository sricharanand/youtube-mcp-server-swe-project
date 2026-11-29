"""CLI sign-out and quota, fixture provider, scrubber, recorder (DATA-6, LEG-4, SEC-8, TQ-5)."""

import json
import sys
from pathlib import Path

import pytest

from ytintel import cli
from ytintel.adapters.storage import Database
from ytintel.adapters.youtube.fixture_provider import FixtureYouTubeProvider
from ytintel.config import Settings
from ytintel.domain.errors import ErrorCode, YtIntelError
from ytintel.domain.models import Scope, VideoId
from ytintel.ports.credentials import OAuthGrant

ROOT = Path(__file__).parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import record_fixtures  # noqa: E402
import scrub_fixtures  # noqa: E402

BASIC = ROOT / "tests" / "fixtures" / "domain" / "basic.json"


class MemoryStore:
    def __init__(self, grant: OAuthGrant | None, log: list[str]) -> None:
        self.grant = grant
        self.log = log

    def load(self) -> OAuthGrant | None:
        return self.grant

    def save(self, grant: OAuthGrant) -> None:
        self.grant = grant

    def delete(self) -> None:
        self.log.append("delete")
        self.grant = None


def settings(tmp_path: Path) -> Settings:
    return Settings(data_dir=tmp_path / "data", config_file=tmp_path / "config.toml")


@pytest.mark.req("DATA-6", "LEG-3", "LEG-4")
@pytest.mark.parametrize("online", [True, False])
def test_logout_revokes_then_deletes_everything(tmp_path: Path, capsys, online: bool) -> None:
    config = settings(tmp_path)
    Database(config.db_path)
    log: list[str] = []
    grant = OAuthGrant("1//planted", None, None, frozenset({Scope.READONLY}))

    def revoke(token: str) -> bool:
        log.append("revoke")
        return online

    assert cli.logout(config, MemoryStore(grant, log), revoke) == 0
    assert log == ["revoke", "delete"]
    assert list(config.data_dir.glob("ytintel.db*")) == []
    out = capsys.readouterr().out
    assert "YouTube" in out and "not affected" in out
    assert (cli.PERMISSIONS_URL in out) is not online
    assert "1//planted" not in out


@pytest.mark.req("DATA-6")
def test_logout_when_signed_out_still_deletes_the_database(tmp_path: Path, capsys) -> None:
    config = settings(tmp_path)
    Database(config.db_path)
    assert cli.logout(config, MemoryStore(None, []), lambda _t: pytest.fail("no token")) == 0
    assert not config.db_path.exists()
    assert "No stored sign-in" in capsys.readouterr().out


@pytest.mark.req("DATA-6")
def test_logout_deletes_the_database_even_without_a_keyring(tmp_path: Path, capsys) -> None:
    class Broken(MemoryStore):
        def load(self) -> OAuthGrant | None:
            raise YtIntelError(ErrorCode.INTERNAL_ERROR, case="keyring_unavailable")

    config = settings(tmp_path)
    Database(config.db_path)
    assert cli.logout(config, Broken(None, []), lambda _t: True) == 1
    assert not config.db_path.exists()
    assert "Could not delete: the stored sign-in" in capsys.readouterr().out


@pytest.mark.req("AUTH-6")
def test_quota_shows_both_buckets(tmp_path: Path, capsys) -> None:
    assert cli.quota(settings(tmp_path)) == 0
    out = capsys.readouterr().out
    assert "100 left" in out and "10000 left" in out and "Pacific" in out


@pytest.mark.req("C-6", "TQ-5")
def test_fixture_provider_counts_calls_and_writes() -> None:
    provider = FixtureYouTubeProvider.from_file(BASIC)
    assert len(provider.search_videos("anything")) == 5
    assert provider.get_videos([VideoId("missing0000")]) == []
    assert provider.write_count == 0
    playlist = provider.insert_playlist("t", "d")
    provider.insert_playlist_item(playlist, VideoId("vidfixture1"), 0)
    assert provider.write_count == 2
    assert provider.created[playlist] == ["vidfixture1"]
    assert provider.count("search_videos") == 1


@pytest.mark.req("SAFE-4", "TQ-5")
def test_fixture_provider_can_fail_a_chosen_call() -> None:
    provider = FixtureYouTubeProvider.from_file(BASIC)
    provider.fail_on("insert_playlist_item", 2, ErrorCode.UPSTREAM_ERROR)
    playlist = provider.insert_playlist("t", "d")
    provider.insert_playlist_item(playlist, VideoId("vidfixture1"), 0)
    with pytest.raises(YtIntelError):
        provider.insert_playlist_item(playlist, VideoId("vidfixture2"), 1)
    assert provider.created[playlist] == ["vidfixture1"]


@pytest.mark.req("SEC-8")
def test_scrubber_removes_personal_data_consistently() -> None:
    real = "UCabcdefghijklmnopqrstuv"
    raw = {
        "etag": "abc",
        "items": [
            {
                "kind": "youtube#channel",
                "id": real,
                "snippet": {
                    "title": "Real Person",
                    "customUrl": "@realperson",
                    "description": "Mail me@real.example or see https://real.example",
                },
            },
            {"snippet": {"channelId": real, "channelTitle": "Real Person"}},
        ],
    }
    clean = scrub_fixtures.Scrubber().scrub(raw)
    text = json.dumps(clean)
    for secret in (real, "Real Person", "realperson", "me@real.example", "real.example", "etag"):
        assert secret not in text
    assert clean["items"][0]["id"] == clean["items"][1]["snippet"]["channelId"]
    assert len(clean["items"][0]["id"]) == 24
    assert scrub_fixtures.Scrubber().scrub(clean) == clean


@pytest.mark.req("SEC-8")
def test_committed_fixtures_hold_no_email_address() -> None:
    assert scrub_fixtures.real_emails(ROOT / "tests" / "fixtures") == []


@pytest.mark.req("TQ-5")
def test_recorder_refuses_to_start_over_budget(capsys) -> None:
    argv = ["similar-videos", "--video", "x", "--budget-searches", "2", "--budget-units", "50"]
    assert record_fixtures.main(argv) == 1
    assert "Over budget" in capsys.readouterr().out
