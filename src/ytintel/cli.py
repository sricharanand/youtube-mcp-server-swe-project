"""`ytintel` command line: sign in and out, and show quota (AUTH-2, AUTH-6, DATA-6, LEG-4).

    ytintel auth login    sign in now, so the first tool call doesn't have to wait
    ytintel auth status   whether a sign-in is stored, and what it allows
    ytintel auth logout   revoke the sign-in at Google, delete the token and the database
    ytintel quota         today's searches and units, and when they reset

`login` exists because consent takes about a minute (spike S1) and an MCP client may give
up on a tool call that waits that long. Signing in from a terminal first sidesteps it.

A person runs this in a terminal, so unlike the server it may print.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Sequence

from ytintel.adapters.auth.credential_store import KeyringCredentialStore
from ytintel.adapters.auth.oauth import GoogleAuth, covers, revoke
from ytintel.adapters.clock import SystemClock
from ytintel.adapters.storage import Database, SqliteQuotaLedger
from ytintel.config import ConfigError, Settings, load_settings
from ytintel.domain.errors import YtIntelError
from ytintel.domain.models import Scope
from ytintel.observability.logging import configure_logging
from ytintel.ports.credentials import CredentialStore, OAuthGrant
from ytintel.services.quota_status import get_quota_status

PERMISSIONS_URL = "https://myaccount.google.com/permissions"
SEVEN_DAYS = "While the Google project is in Testing mode a sign-in lasts 7 days (C-4)."


def _say(text: str) -> None:
    sys.stdout.write(text + "\n")


def _sign_out(store: CredentialStore, revoke_token: Callable[[str], bool]) -> None:
    grant = store.load()
    if grant is None:
        _say("No stored sign-in.")
        return
    # Revoke first, while we still hold the token (LEG-4).
    revoked = revoke_token(grant.refresh_token)
    store.delete()
    if revoked:
        _say("Access revoked at Google and the stored sign-in deleted.")
    else:
        _say(
            "The stored sign-in was deleted, but it could not be revoked at Google.\n"
            f"Remove the app's access yourself at {PERMISSIONS_URL}"
        )


def logout(
    settings: Settings,
    store: CredentialStore,
    revoke_token: Callable[[str], bool] = revoke,
) -> int:
    failed: list[str] = []
    try:
        _sign_out(store, revoke_token)
    except YtIntelError:  # no usable keyring: still delete the local data (DATA-6)
        failed.append("the stored sign-in")
    path = settings.db_path
    for file in (path, path.with_name(path.name + "-wal"), path.with_name(path.name + "-shm")):
        try:
            file.unlink(missing_ok=True)
        except OSError:
            failed.append(str(file))
    if failed:
        _say("Could not delete: " + ", ".join(failed))
        _say("Close your AI client (it keeps the server running) and run this again.")
        _say(f"You can also remove the app's access at {PERMISSIONS_URL}")
        return 1
    _say("Local database (cache, quota ledger, previews) deleted.")
    _say("Data held by YouTube, including playlists you created, is not affected.")
    # A running server keeps its credentials in memory, and on macOS and Linux deleting
    # the open database does not stop it.
    _say("Close your AI client so a running server forgets the sign-in.")
    return 0


def _describe(grant: OAuthGrant) -> list[str]:
    allowed = "read your YouTube data"
    if Scope.FORCE_SSL in grant.scopes:
        allowed += ", and create playlists in your account"
    return [f"Signed in. The stored sign-in can {allowed}.", SEVEN_DAYS]


def status(store: CredentialStore) -> int:
    """What is stored, without touching the network or revealing any of it."""
    grant = store.load()
    if grant is None:
        _say("Not signed in. Public searches still work; your own data and playlists need")
        _say("a sign-in. Run: ytintel auth login")
        return 0
    for line in _describe(grant):
        _say(line)
    _say(f"To remove it: ytintel auth logout, or {PERMISSIONS_URL}")
    return 0


def login(settings: Settings, store: CredentialStore, *, write: bool = False) -> int:
    """Sign in from the terminal, so no tool call has to wait for consent (AUTH-2)."""
    grant = store.load()
    wanted = Scope.FORCE_SSL if write else Scope.READONLY
    if grant is not None and covers(grant.scopes, wanted):
        _say("Already signed in; nothing to do.")
        for line in _describe(grant):
            _say(line)
        return 0
    if write:
        _say("Asking for permission to create playlists as well as to read.")
    _say("A browser window will open for Google's consent screen.")
    auth = GoogleAuth(store, settings.require_client_secret)
    try:
        auth.credentials_for(wanted)
    except YtIntelError as exc:
        url = exc.details.get("sign_in_url")
        if url is None:
            raise
        # The listener lives in this process, so stay until the link is used (IF-UI-7).
        _say("No browser could be opened. Open this link to sign in:")
        _say(str(url))
        auth.wait_for_pending()
    stored = store.load()
    if stored is None or not covers(stored.scopes, wanted):
        _say("Sign-in did not complete.")
        return 1
    for line in _describe(stored):
        _say(line)
    return 0


def quota(settings: Settings) -> int:
    usage = get_quota_status(SqliteQuotaLedger(Database(settings.db_path)), SystemClock())
    _say(f"Searches: {usage.searches_used} used, {usage.searches_remaining} left")
    _say(f"Units:    {usage.units_used} used, {usage.units_remaining} left")
    _say(f"Resets:   {usage.resets_at:%Y-%m-%d %H:%M} UTC (midnight Pacific Time)")
    _say("Counts only the calls made from this computer.")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ytintel", description="YouTube Intel account tools.")
    commands = parser.add_subparsers(dest="command", required=True)
    auth = commands.add_parser("auth", help="sign-in commands")
    auth_commands = auth.add_subparsers(dest="auth_command", required=True)
    sign_in = auth_commands.add_parser("login", help="sign in now, before using a tool")
    sign_in.add_argument(
        "--write",
        action="store_true",
        help="also ask for permission to create playlists (AUTH-2)",
    )
    auth_commands.add_parser("status", help="show whether a sign-in is stored")
    auth_commands.add_parser("logout", help="revoke access and delete local data")
    commands.add_parser("quota", help="show today's quota use")
    args = parser.parse_args(argv)

    try:
        settings = load_settings()
        configure_logging("WARNING")
        if args.command == "quota":
            return quota(settings)
        if args.auth_command == "status":
            return status(KeyringCredentialStore())
        if args.auth_command == "login":
            return login(settings, KeyringCredentialStore(), write=args.write)
        return logout(settings, KeyringCredentialStore())
    except ConfigError as exc:
        _say(str(exc))
    except YtIntelError as exc:
        _say(f"Failed: {exc}. See the log lines above.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
