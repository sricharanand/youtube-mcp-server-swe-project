"""Config loader tests (#20)."""

from pathlib import Path

import pytest

from ytintel import config
from ytintel.config import ConfigError, load_settings


def _env(tmp_path: Path, toml: str | None = None, **extra: str) -> dict[str, str]:
    config = tmp_path / "config.toml"
    if toml is not None:
        config.write_text(toml, encoding="utf-8")
    return {"YTINTEL_CONFIG_FILE": str(config), **extra}


@pytest.mark.req("SEC-7")
def test_defaults_when_nothing_is_configured(tmp_path: Path) -> None:
    settings = load_settings(_env(tmp_path))
    assert settings.youtube_api_key is None
    assert settings.provider == "google"
    assert settings.log_level == "INFO"


@pytest.mark.req("SEC-7")
def test_environment_overrides_file(tmp_path: Path) -> None:
    env = _env(
        tmp_path,
        'youtube_api_key = "from-file"\nlog_level = "debug"\n',
        YTINTEL_YOUTUBE_API_KEY="from-env",
    )
    settings = load_settings(env)
    assert settings.require_api_key() == "from-env"
    assert settings.log_level == "DEBUG"


@pytest.mark.req("SEC-7")
@pytest.mark.parametrize("value", [None, "", "   "])
def test_missing_api_key_names_the_setting(tmp_path: Path, value: str | None) -> None:
    extra = {} if value is None else {"YTINTEL_YOUTUBE_API_KEY": value}
    with pytest.raises(ConfigError) as err:
        load_settings(_env(tmp_path, **extra)).require_api_key()
    assert err.value.setting == "youtube_api_key"
    assert "YTINTEL_YOUTUBE_API_KEY" in err.value.next_step


@pytest.mark.req("SEC-6")
def test_api_key_is_not_in_repr(tmp_path: Path) -> None:
    settings = load_settings(_env(tmp_path, YTINTEL_YOUTUBE_API_KEY="planted-secret"))
    assert "planted-secret" not in repr(settings)
    assert "planted-secret" not in str(settings.model_dump())


@pytest.mark.req("SEC-7")
@pytest.mark.parametrize("setting", ["client_secret_path", "data_dir"])
def test_paths_inside_a_repository_are_refused(tmp_path: Path, setting: str) -> None:
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    env = _env(tmp_path, **{f"YTINTEL_{setting.upper()}": str(repo / "inside")})
    with pytest.raises(ConfigError) as err:
        load_settings(env)
    assert err.value.setting == setting


@pytest.mark.req("SEC-7")
def test_client_secret_must_exist(tmp_path: Path) -> None:
    env = _env(tmp_path, YTINTEL_CLIENT_SECRET_PATH=str(tmp_path / "nope.json"))
    with pytest.raises(ConfigError) as err:
        load_settings(env).require_client_secret()
    assert err.value.setting == "client_secret_path"


@pytest.mark.req("SEC-7")
def test_existing_client_secret_is_returned(tmp_path: Path) -> None:
    secret = tmp_path / "client.json"
    secret.write_text("{}", encoding="utf-8")
    env = _env(tmp_path, YTINTEL_CLIENT_SECRET_PATH=str(secret))
    assert load_settings(env).require_client_secret() == secret.resolve()


@pytest.mark.req("SEC-7")
@pytest.mark.parametrize("toml", ["not = = toml", 'api_kye = "typo"', 'provider = "scraper"'])
def test_bad_config_file_raises_config_error(tmp_path: Path, toml: str) -> None:
    with pytest.raises(ConfigError):
        load_settings(_env(tmp_path, toml))


def _dotfiles_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A home folder that is itself a git repository, with the app's default dirs inside it."""
    home = (tmp_path / "home").resolve()
    (home / ".git").mkdir(parents=True)
    monkeypatch.setattr(Path, "home", lambda: home)
    monkeypatch.setattr(config, "default_config_file", lambda: home / ".config/ytintel/config.toml")
    monkeypatch.setattr(config, "default_data_dir", lambda: home / ".local/share/ytintel")
    return home


@pytest.mark.req("SEC-7")
def test_default_dirs_work_when_home_is_a_git_repository(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = _dotfiles_home(tmp_path, monkeypatch)
    secret = home / ".config/ytintel/client.json"
    secret.parent.mkdir(parents=True)
    secret.write_text("{}", encoding="utf-8")

    settings = load_settings({"YTINTEL_CLIENT_SECRET_PATH": str(secret)})

    assert settings.data_dir == home / ".local/share/ytintel"
    assert settings.require_client_secret() == secret


@pytest.mark.req("SEC-7")
@pytest.mark.parametrize("inside", ["elsewhere", "project/.git"])
def test_other_paths_in_a_git_home_are_still_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, inside: str
) -> None:
    home = _dotfiles_home(tmp_path, monkeypatch)
    target = home / "elsewhere"
    if inside == "project/.git":  # a repository nested inside the app's own data dir
        target = home / ".local/share/ytintel/project"
        (target / ".git").mkdir(parents=True)
    with pytest.raises(ConfigError) as err:
        load_settings({"YTINTEL_DATA_DIR": str(target)})
    assert err.value.setting == "data_dir"
