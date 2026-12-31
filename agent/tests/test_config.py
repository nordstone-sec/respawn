"""Tests of reading and validating config.toml."""

from pathlib import Path

import pytest

from respawn_agent.config import Config, ConfigError, load_config

EXAMPLE_FILE = Path(__file__).parents[1] / "config.example.toml"


@pytest.fixture
def valid_text(tmp_path):
    """A correct configuration with paths that are absolute on any system."""
    return f"""
[backup]
folders = ['{tmp_path / "data"}']
exclude = ['*.tmp']

[restic]
repository = '{tmp_path / "backups"}'
password_file = '{tmp_path / "restic.password"}'

[agent]
data_dir = '{tmp_path / "agent"}'

[recipe]
profile_dir = '{tmp_path / "profile"}'
"""


@pytest.fixture
def load_text(tmp_path):
    """Return a function that saves text as config.toml and loads it."""

    def load(text, encoding="utf-8"):
        path = tmp_path / "config.toml"
        path.write_text(text, encoding=encoding)
        return load_config(path)

    return load


def test_reads_all_settings(load_text, valid_text, tmp_path):
    assert load_text(valid_text) == Config(
        folders=(tmp_path / "data",),
        exclude=("*.tmp",),
        repository=str(tmp_path / "backups"),
        password_file=tmp_path / "restic.password",
        data_dir=tmp_path / "agent",
        profile_dir=tmp_path / "profile",
    )


def test_exclude_is_optional(load_text, valid_text):
    config = load_text(valid_text.replace("exclude = ['*.tmp']", ""))

    assert config.exclude == ()


def test_accepts_file_with_bom(load_text, valid_text):
    assert load_text(valid_text, encoding="utf-8-sig").exclude == ("*.tmp",)


def test_example_file_is_valid():
    config = load_config(EXAMPLE_FILE)

    assert config.repository == r"D:\RespawnTest\kopie"


def test_missing_file_is_reported(tmp_path):
    with pytest.raises(ConfigError, match="Cannot read"):
        load_config(tmp_path / "config.toml")


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ("[backup]", "[backup", "not a valid TOML file"),
        ("[agent]", "[agnet]", "Unknown section or setting: agnet"),
        ("exclude =", "excludes =", r"Unknown setting: \[backup\] excludes"),
        ("repository =", "# repository =", r"Missing setting: \[restic\] repository"),
        ("exclude = ['*.tmp']", "exclude = '*.tmp'", "must be a list"),
        ("exclude = ['*.tmp']", "exclude = ['']", "must be a list of non-empty"),
        ("data_dir = '", "data_dir = '' # '", "must be a non-empty text"),
        ("data_dir = '", "data_dir = 'agent' # '", "must be a full path"),
        ("folders = [", "folders = [] # [", "at least one folder"),
    ],
)
def test_mistake_is_reported(load_text, valid_text, old, new, message):
    assert old in valid_text

    with pytest.raises(ConfigError, match=message):
        load_text(valid_text.replace(old, new))
