"""Reads and validates the agent configuration file (config.toml)."""

import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ALLOWED_KEYS = {
    "backup": {"folders", "exclude"},
    "restic": {"repository", "password_file"},
    "agent": {"data_dir"},
    "recipe": {"profile_dir"},
}


class ConfigError(Exception):
    """The configuration file is missing or contains a mistake."""


@dataclass(frozen=True)
class Config:
    """Validated settings of the agent."""

    folders: tuple[Path, ...]
    exclude: tuple[str, ...]
    repository: str
    password_file: Path
    data_dir: Path
    profile_dir: Path


def load_config(path: Path) -> Config:
    """Read the configuration file and return validated settings."""
    data = _read_toml(path)
    _reject_unknown_names(data)

    folders = _text_list(data, "backup", "folders")
    if not folders:
        raise ConfigError("[backup] folders must contain at least one folder")

    return Config(
        folders=tuple(_absolute_path(f, "backup", "folders") for f in folders),
        exclude=_text_list(data, "backup", "exclude", default=[]),
        repository=_text(data, "restic", "repository"),
        password_file=_absolute_path(
            _text(data, "restic", "password_file"), "restic", "password_file"
        ),
        data_dir=_absolute_path(_text(data, "agent", "data_dir"), "agent", "data_dir"),
        profile_dir=_absolute_path(
            _text(data, "recipe", "profile_dir"), "recipe", "profile_dir"
        ),
    )


def _read_toml(path: Path) -> dict[str, Any]:
    try:
        # "utf-8-sig" also accepts the BOM that some Windows editors add.
        return tomllib.loads(path.read_text(encoding="utf-8-sig"))
    except OSError as error:
        raise ConfigError(f"Cannot read {path}: {error.strerror}") from error
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        raise ConfigError(f"{path} is not a valid TOML file: {error}") from error


def _reject_unknown_names(data: dict[str, Any]) -> None:
    """Catch typos, which would otherwise be silently ignored."""
    for section, values in data.items():
        if section not in ALLOWED_KEYS:
            raise ConfigError(f"Unknown section or setting: {section}")
        if not isinstance(values, dict):
            raise ConfigError(f"{section} must be a section: [{section}]")
        for key in values:
            if key not in ALLOWED_KEYS[section]:
                raise ConfigError(f"Unknown setting: [{section}] {key}")


def _value(data: dict[str, Any], section: str, key: str) -> Any:
    try:
        return data[section][key]
    except KeyError:
        raise ConfigError(f"Missing setting: [{section}] {key}") from None


def _text(data: dict[str, Any], section: str, key: str) -> str:
    value = _value(data, section, key)
    if not _is_text(value):
        raise ConfigError(f"[{section}] {key} must be a non-empty text")
    return value


def _text_list(
    data: dict[str, Any], section: str, key: str, default: list[str] | None = None
) -> tuple[str, ...]:
    if default is not None and key not in data.get(section, {}):
        return tuple(default)
    value = _value(data, section, key)
    if not isinstance(value, list) or not all(_is_text(item) for item in value):
        raise ConfigError(f"[{section}] {key} must be a list of non-empty texts")
    return tuple(value)


def _is_text(value: Any) -> bool:
    return isinstance(value, str) and value.strip() != ""


def _absolute_path(text: str, section: str, key: str) -> Path:
    # Task Scheduler starts the agent in another folder, so a relative path
    # would point to a different place than the user expects.
    path = Path(text)
    if not path.is_absolute():
        raise ConfigError(f"[{section}] {key} must be a full path, got: {text}")
    return path
