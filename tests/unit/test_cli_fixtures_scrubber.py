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
from ytintel.ports.credentials import CredentialStore, OAuthGrant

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


@pytest.mark.req("AUTH-2")
def test_status_says_what_is_stored_without_revealing_it(tmp_path: Path, capsys) -> None:
    grant = OAuthGrant("1//planted", None, None, frozenset({Scope.READONLY}))
    assert cli.status(MemoryStore(grant, [])) == 0
    out = capsys.readouterr().out
    assert "read your YouTube data" in out
    assert "create playlists" not in out  # read-only grant
    assert "7 days" in out
    assert "1//planted" not in out


@pytest.mark.req("AUTH-2")
def test_status_when_signed_out_points_at_login(capsys) -> None:
    assert cli.status(MemoryStore(None, [])) == 0
    assert "ytintel auth login" in capsys.readouterr().out


@pytest.mark.req("AUTH-2")
def test_status_reports_write_access_when_granted(capsys) -> None:
    both = frozenset({Scope.READONLY, Scope.FORCE_SSL})
    assert cli.status(MemoryStore(OAuthGrant("1//x", None, None, both), [])) == 0
    assert "create playlists" in capsys.readouterr().out


@pytest.mark.req("AUTH-2")
@pytest.mark.parametrize(
    ("stored", "write", "expected"),
    [
        (frozenset({Scope.READONLY}), False, "Already signed in"),
        (frozenset({Scope.READONLY, Scope.FORCE_SSL}), True, "Already signed in"),
    ],
)
def test_login_does_nothing_when_the_scope_is_already_held(
    tmp_path: Path, capsys, monkeypatch, stored, write, expected
) -> None:
    def no_sign_in(*_a: object, **_k: object) -> object:
        pytest.fail("login must not start a consent flow when the scope is already held")

    monkeypatch.setattr(cli, "GoogleAuth", no_sign_in)
    store = MemoryStore(OAuthGrant("1//x", None, None, stored), [])
    assert cli.login(settings(tmp_path), store, write=write) == 0
    assert expected in capsys.readouterr().out


@pytest.mark.req("AUTH-2")
def test_login_asks_for_write_access_only_when_requested(tmp_path: Path, capsys, monkeypatch):
    asked: list[Scope] = []
    store = MemoryStore(None, [])

    class FakeAuth:
        def __init__(self, store_: CredentialStore, _path: object) -> None:
            self._store = store_

        def credentials_for(self, scope: Scope) -> None:
            asked.append(scope)
            self._store.save(OAuthGrant("1//new", None, None, frozenset({scope})))

    monkeypatch.setattr(cli, "GoogleAuth", FakeAuth)
    assert cli.login(settings(tmp_path), store, write=True) == 0
    assert asked == [Scope.FORCE_SSL]
    out = capsys.readouterr().out
    assert "create playlists" in out and "1//new" not in out


@pytest.mark.req("SEC-8", "TQ-5")
def test_scrubber_keeps_video_titles() -> None:
    video = {
        "kind": "youtube#video",
        "snippet": {"title": "Vectors | Chapter 1", "channelTitle": "Real Person"},
        "statistics": {"viewCount": "1"},
    }
    clean = scrub_fixtures.Scrubber().scrub(video)
    assert clean["snippet"]["title"] == "Vectors | Chapter 1"
    assert clean["snippet"]["channelTitle"] == "Fixture channel 1"


@pytest.mark.req("SEC-8")
def test_scrubber_ids_stay_linked_whole_and_unique_across_runs() -> None:
    suffix = "abcdefghijklmnopqrstuv"
    scrubber = scrub_fixtures.Scrubber()
    channel, uploads = scrubber.scrub(["UC" + suffix, "UU" + suffix])
    assert uploads == "UU" + channel[2:]
    assert scrubber.text("xxUC" + suffix) == "xxUC" + suffix
    later = scrub_fixtures.Scrubber()
    later.seed(channel)
    assert later.scrub("UC" + suffix[::-1]) != channel


@pytest.mark.req("IF-UI-7", "AUTH-2")
def test_login_without_a_browser_prints_the_link_and_waits(
    tmp_path: Path, capsys, monkeypatch
) -> None:
    store = MemoryStore(None, [])

    class NoBrowserAuth:
        def __init__(self, store_: CredentialStore, _path: object) -> None:
            self._store = store_

        def credentials_for(self, _scope: Scope) -> None:
            raise YtIntelError(
                ErrorCode.AUTH_REQUIRED,
                case="no_browser",
                details={"sign_in_url": "https://accounts.google.com/x"},
            )

        def wait_for_pending(self) -> None:
            self._store.save(OAuthGrant("1//new", None, None, frozenset({Scope.READONLY})))

    monkeypatch.setattr(cli, "GoogleAuth", NoBrowserAuth)
    assert cli.login(settings(tmp_path), store) == 0
    assert "https://accounts.google.com/x" in capsys.readouterr().out


@pytest.mark.req("AUTH-2")
def test_login_to_read_accepts_a_write_only_grant(tmp_path: Path, capsys) -> None:
    store = MemoryStore(OAuthGrant("1//x", None, None, frozenset({Scope.FORCE_SSL})), [])
    assert cli.login(settings(tmp_path), store) == 0
    assert "Already signed in" in capsys.readouterr().out
