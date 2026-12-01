"""Sign-in, scopes, refresh and the keyring store (AUTH-1 to AUTH-4, SEC-1, IF-UI-7)."""

# ruff: noqa: S105, S106, S310 - planted fake secrets and our own loopback port

import threading
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from google.auth import exceptions as google_auth_errors
from keyring.errors import NoKeyringError, PasswordDeleteError

from ytintel.adapters.auth import oauth
from ytintel.adapters.auth.credential_store import KeyringCredentialStore
from ytintel.adapters.auth.loopback import LoopbackReceiver
from ytintel.adapters.auth.oauth import GoogleAuth, revoke
from ytintel.domain.errors import ErrorCode, YtIntelError
from ytintel.domain.models import Scope
from ytintel.ports.credentials import OAuthGrant

REFRESH = "1//planted-refresh-token"


class FakeKeyring:
    def __init__(self) -> None:
        self.items: dict[tuple[str, str], str] = {}

    def get_password(self, service: str, user: str) -> str | None:
        return self.items.get((service, user))

    def set_password(self, service: str, user: str, value: str) -> None:
        self.items[(service, user)] = value

    def delete_password(self, service: str, user: str) -> None:
        if (service, user) not in self.items:
            raise PasswordDeleteError("none")
        del self.items[(service, user)]


class FakeFlow:
    """Stands in for InstalledAppFlow; `world.granted` is what the user agrees to."""

    def __init__(self, world: "World", scopes: list[str]) -> None:
        self.world = world
        self.requested = scopes
        self.client_config = {"client_id": "id", "client_secret": "GOCSPX-planted"}
        self.redirect_uri = ""

    def authorization_url(self, **_: Any) -> tuple[str, str]:
        return "https://accounts.google.com/o/oauth2/auth?x=1", "the-state"

    def fetch_token(self, code: str) -> dict[str, Any]:
        self.credentials = SimpleNamespace(refresh_token=REFRESH, token="ya29.a", expiry=None)
        granted = self.world.granted
        return {"scope": self.requested if granted is None else granted}


class FakeReceiver:
    redirect_uri = "http://127.0.0.1:1/"

    def __init__(self, world: "World") -> None:
        self.world = world

    def wait(self) -> dict[str, str] | None:
        self.world.waited.set()
        return self.world.answer

    def close(self) -> None:
        pass


class World:
    def __init__(self) -> None:
        self.keyring = FakeKeyring()
        self.store = KeyringCredentialStore(self.keyring)
        self.flows: list[FakeFlow] = []
        self.granted: list[str] | None = None
        self.answer: dict[str, str] | None = {"state": "the-state", "code": "the-code"}
        self.browser_works = True
        self.refresh_fails = False
        self.waited = threading.Event()
        self.auth = GoogleAuth(
            self.store,
            lambda: Path("client_secret.json"),
            receiver_factory=lambda: FakeReceiver(self),
            open_browser=lambda _url: self.browser_works,
            flow_factory=self._flow,
            refresh=self._refresh,
        )

    def _flow(self, _path: str, scopes: list[str]) -> FakeFlow:
        flow = FakeFlow(self, scopes)
        self.flows.append(flow)
        return flow

    def _refresh(self, creds: Any) -> None:
        if self.refresh_fails:
            raise google_auth_errors.RefreshError("invalid_grant")
        creds.token = "ya29.fresh"

    def consents(self) -> list[list[str]]:
        return [f.requested for f in self.flows if f.redirect_uri]

    def signed_in(self, *scopes: Scope) -> None:
        self.store.save(OAuthGrant(REFRESH, None, None, frozenset(scopes)))


@pytest.fixture
def world() -> World:
    return World()


def code_of(action) -> ErrorCode:
    with pytest.raises(YtIntelError) as caught:
        action()
    return caught.value.code


@pytest.mark.req("AUTH-1")
def test_first_sign_in_asks_for_read_only_and_nothing_else(world: World) -> None:
    world.auth.credentials_for(Scope.READONLY)
    assert world.consents() == [[Scope.READONLY.value]]


@pytest.mark.req("AUTH-2", "BR-2")
def test_a_reader_is_never_asked_for_write_access(world: World) -> None:
    for _ in range(3):
        world.auth.credentials_for(Scope.READONLY)
    assert world.consents() == [[Scope.READONLY.value]]


@pytest.mark.req("AUTH-2")
def test_first_write_asks_once_for_both_and_replaces_the_token(world: World) -> None:
    world.signed_in(Scope.READONLY)
    world.auth.credentials_for(Scope.FORCE_SSL)
    world.auth.credentials_for(Scope.FORCE_SSL)
    assert world.consents() == [[Scope.READONLY.value, Scope.FORCE_SSL.value]]
    assert world.store.load().scopes == {Scope.READONLY, Scope.FORCE_SSL}


@pytest.mark.req("AUTH-2")
def test_a_create_with_no_sign_in_still_asks_only_once(world: World) -> None:
    world.auth.credentials_for(Scope.FORCE_SSL)
    assert world.consents() == [[Scope.READONLY.value, Scope.FORCE_SSL.value]]


@pytest.mark.req("AUTH-3")
def test_declined_write_access_is_insufficient_scope(world: World) -> None:
    world.signed_in(Scope.READONLY)
    world.granted = [Scope.READONLY.value]
    write = lambda: world.auth.credentials_for(Scope.FORCE_SSL)  # noqa: E731
    assert code_of(write) is ErrorCode.INSUFFICIENT_SCOPE
    world.answer = {"state": "the-state", "error": "access_denied"}
    assert code_of(write) is ErrorCode.INSUFFICIENT_SCOPE


@pytest.mark.req("AUTH-4", "C-4")
def test_an_expired_refresh_token_is_deleted(world: World) -> None:
    world.signed_in(Scope.READONLY)
    world.refresh_fails = True
    assert code_of(lambda: world.auth.credentials_for(Scope.READONLY)) is ErrorCode.AUTH_REQUIRED
    assert world.store.load() is None
    assert world.consents() == []


@pytest.mark.req("IF-COM-3", "AUTH-4")
@pytest.mark.parametrize("answer", [None, {"state": "forged", "code": "c"}, {"state": "the-state"}])
def test_timeout_wrong_state_and_refusal_store_nothing(world: World, answer) -> None:
    world.answer = answer
    assert code_of(lambda: world.auth.credentials_for(Scope.READONLY)) is ErrorCode.AUTH_REQUIRED
    assert world.keyring.items == {}


@pytest.mark.req("IF-UI-7")
def test_without_a_browser_the_error_carries_the_link(world: World) -> None:
    world.browser_works = False
    with pytest.raises(YtIntelError) as caught:
        world.auth.credentials_for(Scope.READONLY)
    assert caught.value.details["sign_in_url"].startswith("https://accounts.google.com/")
    assert world.waited.wait(5)
    for thread in threading.enumerate():
        if thread.name == "ytintel-sign-in":
            thread.join(5)
    assert world.store.load() is not None


class HeldReceiver(FakeReceiver):
    def wait(self) -> dict[str, str] | None:
        self.world.waited.set()
        assert self.world.release.wait(5)
        return self.world.answer


@pytest.mark.req("IF-UI-7")
def test_a_retry_while_the_link_waits_gets_the_same_link(world: World) -> None:
    world.browser_works = False
    world.release = threading.Event()
    world.auth._receiver_factory = lambda: HeldReceiver(world)
    links = []
    for _ in range(2):
        with pytest.raises(YtIntelError) as caught:
            world.auth.credentials_for(Scope.READONLY)
        links.append(caught.value.details["sign_in_url"])
    assert links[0] == links[1]
    assert len(world.consents()) == 1
    world.release.set()
    world.auth.wait_for_pending()
    assert world.store.load() is not None


@pytest.mark.req("AUTH-1", "AUTH-2")
def test_cancelling_a_first_ever_write_sign_in_is_auth_required(world: World) -> None:
    world.answer = {"state": "the-state", "error": "access_denied"}
    assert code_of(lambda: world.auth.credentials_for(Scope.FORCE_SSL)) is ErrorCode.AUTH_REQUIRED


@pytest.mark.req("IF-COM-3")
@pytest.mark.enable_socket
def test_loopback_ignores_requests_that_are_not_the_redirect() -> None:
    receiver = LoopbackReceiver(timeout=10)
    result: list[Any] = []
    waiter = threading.Thread(target=lambda: result.append(receiver.wait()))
    waiter.start()
    base = receiver.redirect_uri
    for stray in ("", "favicon.ico", "?state=s", "?code=c", "other?code=c&state=s"):
        with pytest.raises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(base + stray, timeout=10)
        assert caught.value.code == 404
    with urllib.request.urlopen(base + "?code=c&state=s", timeout=10) as response:
        assert response.status == 200
    waiter.join(10)
    assert result == [{"code": "c", "state": "s"}]


@pytest.mark.req("IF-COM-3", "IF-UI-7", "IF-COM-1", "SEC-6")
@pytest.mark.enable_socket
def test_loopback_answers_once_prints_nothing_and_closes(capsys) -> None:
    receiver = LoopbackReceiver(timeout=10)
    assert receiver.redirect_uri.startswith("http://127.0.0.1:")
    result: list[Any] = []
    waiter = threading.Thread(target=lambda: result.append(receiver.wait()))
    waiter.start()
    url = receiver.redirect_uri + "?code=planted-code&state=s"
    with urllib.request.urlopen(url, timeout=10) as response:
        assert response.status == 200
    waiter.join(10)
    assert result == [{"code": "planted-code", "state": "s"}]
    captured = capsys.readouterr()
    assert captured.out == "" and "planted-code" not in captured.err
    with pytest.raises(OSError):
        urllib.request.urlopen(url, timeout=2)


@pytest.mark.req("IF-COM-3")
@pytest.mark.enable_socket
def test_loopback_gives_up_after_the_timeout() -> None:
    assert LoopbackReceiver(timeout=0.05).wait() is None


@pytest.mark.req("SEC-1")
def test_the_store_keeps_no_access_token(world: World) -> None:
    world.store.save(OAuthGrant(REFRESH, "ya29.short-lived", None, frozenset({Scope.READONLY})))
    [value] = world.keyring.items.values()
    assert "ya29" not in value
    assert world.store.load().refresh_token == REFRESH
    world.store.delete()
    world.store.delete()
    assert world.store.load() is None


@pytest.mark.req("SEC-1")
def test_a_damaged_entry_reads_as_signed_out(world: World) -> None:
    world.keyring.items[("ytintel", "oauth")] = "not json"
    assert world.store.load() is None


@pytest.mark.req("SEC-1")
def test_no_keyring_means_no_sign_in_rather_than_a_plain_file() -> None:
    class Broken:
        def get_password(self, *_: str) -> str:
            raise NoKeyringError("none")

    assert code_of(KeyringCredentialStore(Broken()).load) is ErrorCode.INTERNAL_ERROR


@pytest.mark.req("LEG-4")
def test_revoke_posts_to_google_and_reports_failure() -> None:
    sent: list[Any] = []

    class Reply:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *_: object) -> None:
            pass

    def ok(request, timeout):
        sent.append(request)
        return Reply()

    def offline(request, timeout):
        raise OSError("offline")

    assert revoke(REFRESH, ok) is True
    assert sent[0].full_url == oauth.REVOKE_URL and sent[0].method == "POST"
    assert REFRESH not in sent[0].full_url
    assert revoke(REFRESH, offline) is False
