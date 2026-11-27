"""Guards on the frozen contracts (#13)."""

import dataclasses

import pytest

from ytintel.domain import models
from ytintel.ports.credentials import OAuthGrant
from ytintel.ports.youtube import YouTubeProvider

WRITE_METHODS = {"insert_playlist", "insert_playlist_item"}


def _public_methods(cls: type) -> set[str]:
    return {name for name in vars(cls) if not name.startswith("_") and callable(vars(cls)[name])}


@pytest.mark.req("SAFE-1", "BR-5")
def test_provider_has_exactly_two_write_methods_and_no_update_or_delete():
    methods = _public_methods(YouTubeProvider)
    assert {m for m in methods if m.startswith("insert")} == WRITE_METHODS
    forbidden = ("update", "delete", "remove", "set_", "modify")
    assert not [m for m in methods if any(word in m for word in forbidden)]


@pytest.mark.req("SEC-5")
def test_youtube_text_fields_are_untrusted():
    for cls, fields in [
        (models.Video, {"title", "description", "channel_title"}),
        (models.Channel, {"title", "description"}),
        (models.Subscription, {"channel_title"}),
        (models.ChannelCount, {"channel_title"}),
    ]:
        types = {f.name: f.type for f in dataclasses.fields(cls)}
        for name in fields:
            assert types[name] == "Untrusted", f"{cls.__name__}.{name} must be Untrusted"


@pytest.mark.req("SEC-6")
def test_oauth_grant_repr_hides_tokens():
    grant = OAuthGrant(
        refresh_token="fake-refresh",  # noqa: S106 - test value, not a secret
        access_token="fake-access",  # noqa: S106 - test value, not a secret
        access_token_expires_at=None,
        scopes=frozenset({models.Scope.READONLY}),
    )
    assert "fake-refresh" not in repr(grant)
    assert "fake-access" not in repr(grant)
