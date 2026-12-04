"""The composition root wires real sign-in, lazily (AUTH-2, IF-COM-1)."""

from __future__ import annotations

import pytest

from ytintel import container
from ytintel.adapters.auth import credential_store
from ytintel.config import ConfigError, Settings


@pytest.fixture
def settings(tmp_path):
    return Settings(
        youtube_api_key="not-a-real-key",
        data_dir=tmp_path / "data",
        config_file=tmp_path / "config.toml",
    )


@pytest.mark.req("IF-COM-1", "AUTH-2")
def test_building_the_container_does_not_read_the_keyring(settings, monkeypatch):
    def boom(*args, **kwargs):
        raise AssertionError("the keyring was read while building the container")

    monkeypatch.setattr(credential_store.keyring, "get_password", boom)
    deps = container.build_container(settings)
    assert deps.ensure_write_scope is not container._no_write_access


@pytest.mark.req("AUTH-2")
def test_the_write_check_names_the_missing_client_file(settings, monkeypatch):
    """No OAuth client file is configured, so step 4 cannot sign in. It says so as a
    configuration problem; nothing is opened and nothing is written."""
    monkeypatch.setattr(credential_store.keyring, "get_password", lambda *a, **k: None)
    deps = container.build_container(settings)
    with pytest.raises(ConfigError):
        deps.ensure_write_scope()
