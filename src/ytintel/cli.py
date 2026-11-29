"""`ytintel` command line: sign out and show quota (DATA-6, LEG-3, LEG-4, AUTH-6).

    ytintel auth logout   revoke the sign-in at Google, delete the token and the database
    ytintel quota         today's searches and units, and when they reset

A person runs this in a terminal, so unlike the server it may print.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Sequence

from ytintel.adapters.auth.credential_store import KeyringCredentialStore
from ytintel.adapters.auth.oauth import revoke
from ytintel.adapters.clock import SystemClock
from ytintel.adapters.storage import Database, SqliteQuotaLedger
from ytintel.config import ConfigError, Settings, load_settings
from ytintel.domain.errors import YtIntelError
from ytintel.observability.logging import configure_logging
from ytintel.ports.credentials import CredentialStore
from ytintel.services.quota_status import get_quota_status

PERMISSIONS_URL = "https://myaccount.google.com/permissions"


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
            "The stored sign-in was deleted, but Google could not be reached to revoke it.\n"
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
    auth_commands.add_parser("logout", help="revoke access and delete local data")
    commands.add_parser("quota", help="show today's quota use")
    args = parser.parse_args(argv)

    try:
        settings = load_settings()
        configure_logging("WARNING")
        if args.command == "quota":
            return quota(settings)
        return logout(settings, KeyringCredentialStore())
    except ConfigError as exc:
        _say(str(exc))
    except YtIntelError as exc:
        _say(f"Failed: {exc}. See the log lines above.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
