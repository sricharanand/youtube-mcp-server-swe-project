"""Settings loader (SEC-7, 03 §2.1).

Load order, later wins: built-in defaults -> ``config.toml`` in the user config dir
-> ``YTINTEL_*`` environment variables.

Secrets and local data never live in the repository: any configured path that
resolves inside a git working tree is refused, and the API key is a ``SecretStr``
so it never shows up in a repr, log line or traceback (SEC-6).

One exception: if the home folder itself is a git repository (dotfiles), the app's own
default config and data directories inside it are still allowed.
"""

from __future__ import annotations

import os
import tomllib
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Literal

import platformdirs
from pydantic import BaseModel, ConfigDict, SecretStr, ValidationError, field_validator

APP_NAME = "ytintel"
ENV_PREFIX = "YTINTEL_"
CONFIG_FILE_ENV = "YTINTEL_CONFIG_FILE"

Provider = Literal["google", "fixture"]
LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR"]


class ConfigError(Exception):
    """A setting is missing or invalid. ``next_step`` tells the user how to fix it."""

    def __init__(self, message: str, *, setting: str | None, next_step: str) -> None:
        super().__init__(message)
        self.message = message
        self.setting = setting
        self.next_step = next_step

    def __str__(self) -> str:
        return f"{self.message} {self.next_step}"


def default_config_file() -> Path:
    return Path(platformdirs.user_config_dir(APP_NAME, appauthor=False)) / "config.toml"


def default_data_dir() -> Path:
    return Path(platformdirs.user_data_dir(APP_NAME, appauthor=False))


def _env_name(field: str) -> str:
    return ENV_PREFIX + field.upper()


def _how_to_set(field: str, config_file: Path) -> str:
    return f"Set {field} in {config_file} or the environment variable {_env_name(field)}."


class Settings(BaseModel):
    """Effective configuration. Immutable; build it with :func:`load_settings`."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    youtube_api_key: SecretStr | None = None
    client_secret_path: Path | None = None
    data_dir: Path
    provider: Provider = "google"
    log_level: LogLevel = "INFO"
    config_file: Path  # where file settings were (or would be) read from; for messages

    @field_validator("youtube_api_key", mode="before")
    @classmethod
    def _blank_key_is_missing(cls, v: Any) -> Any:
        if isinstance(v, str) and not v.strip():
            return None
        return v.strip() if isinstance(v, str) else v

    @field_validator("log_level", mode="before")
    @classmethod
    def _upper_log_level(cls, v: Any) -> Any:
        return v.upper() if isinstance(v, str) else v

    @property
    def db_path(self) -> Path:
        return self.data_dir / "ytintel.db"

    def require_api_key(self) -> str:
        """API key for public reads (FR-1, FR-2, preview). Raises ConfigError if unset."""
        if self.youtube_api_key is None:
            raise ConfigError(
                "No YouTube API key is configured.",
                setting="youtube_api_key",
                next_step=_how_to_set("youtube_api_key", self.config_file),
            )
        return self.youtube_api_key.get_secret_value()

    def require_client_secret(self) -> Path:
        """OAuth desktop client file for user-data tools. Raises ConfigError if unusable."""
        path = self.client_secret_path
        if path is None:
            raise ConfigError(
                "No OAuth client file is configured, so sign-in is not possible.",
                setting="client_secret_path",
                next_step=_how_to_set("client_secret_path", self.config_file),
            )
        if not path.is_file():
            raise ConfigError(
                f"The OAuth client file {path} does not exist.",
                setting="client_secret_path",
                next_step="Download the desktop client JSON from Google Cloud Console and "
                + _how_to_set("client_secret_path", self.config_file),
            )
        return path


_PATH_FIELDS = ("client_secret_path", "data_dir")
_FILE_FIELDS = frozenset(Settings.model_fields) - {"config_file"}


def _git_worktree_containing(path: Path) -> Path | None:
    """The nearest ancestor of ``path`` (or itself) holding a ``.git`` entry, if any."""
    for candidate in (path, *path.parents):
        if (candidate / ".git").exists():
            return candidate
    return None


def _in_app_dir_of_git_home(path: Path, repo: Path) -> bool:
    """True for the app's own default dirs when the only repository is the home folder."""
    if repo != Path.home().resolve():
        return False
    app_dirs = (default_config_file().parent, default_data_dir())
    return any(path.is_relative_to(d.resolve()) for d in app_dirs)


def _refuse_inside_repo(setting: str, path: Path) -> None:
    repo = _git_worktree_containing(path)
    if repo is not None and not _in_app_dir_of_git_home(path, repo):
        raise ConfigError(
            f"{setting} points inside the git repository at {repo}; "
            "secrets and local data must stay out of the repo.",
            setting=setting,
            next_step=f"Move it to a folder outside any repository, e.g. {default_data_dir()}.",
        )


def _normalise_path(raw: Any) -> Any:
    if isinstance(raw, str | os.PathLike):
        return Path(os.path.expandvars(os.fspath(raw))).expanduser().resolve()
    return raw


def _read_config_file(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        with path.open("rb") as fh:
            data = tomllib.load(fh)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ConfigError(
            f"Could not read the config file {path}: {exc}.",
            setting=None,
            next_step="Fix the TOML syntax or delete the file to use defaults.",
        ) from exc
    unknown = sorted(set(data) - _FILE_FIELDS)
    if unknown:
        raise ConfigError(
            f"Unknown setting(s) in {path}: {', '.join(unknown)}.",
            setting=unknown[0],
            next_step=f"Valid settings are: {', '.join(sorted(_FILE_FIELDS))}.",
        )
    return data


def load_settings(env: Mapping[str, str] | None = None) -> Settings:
    """Build Settings from defaults, the config file and the environment.

    ``env`` defaults to ``os.environ``; tests pass a dict instead.
    """
    env = os.environ if env is None else env

    config_file = _normalise_path(env.get(CONFIG_FILE_ENV) or default_config_file())
    _refuse_inside_repo("config file", config_file)

    values: dict[str, Any] = {"data_dir": default_data_dir()}
    values.update(_read_config_file(config_file))
    for field in _FILE_FIELDS:
        raw = env.get(_env_name(field))
        if raw is not None:
            values[field] = raw

    for field in _PATH_FIELDS:
        if values.get(field) not in (None, ""):
            values[field] = _normalise_path(values[field])
            _refuse_inside_repo(field, values[field])
        else:
            values.pop(field, None)
    values.setdefault("data_dir", default_data_dir())

    try:
        return Settings(config_file=config_file, **values)
    except ValidationError as exc:
        first = exc.errors()[0]
        bad = str(first["loc"][0]) if first["loc"] else None
        raise ConfigError(
            f"Invalid value for {bad}: {first['msg']}.",
            setting=bad,
            next_step=_how_to_set(bad, config_file) if bad else "Check the config file.",
        ) from None
