"""Tests of saving the recipe. They use a made-up user profile and programs."""

import json
from pathlib import Path

import pytest

from respawn_agent import recipe
from respawn_agent.config import Config
from respawn_agent.programs import InstalledProgram
from respawn_agent.recipe import RecipeError, save_recipe
from respawn_agent.winget import WingetError


@pytest.fixture
def config(tmp_path):
    profile = tmp_path / "profile"
    vscode = profile / "AppData" / "Roaming" / "Code" / "User"
    vscode.mkdir(parents=True)
    (vscode / "settings.json").write_text('{"editor.fontSize": 14}')
    (profile / ".gitconfig").write_text("[user]\n\tname = Test")
    return Config(
        folders=(tmp_path / "data",),
        exclude=(),
        repository="backups",
        password_file=tmp_path / "restic.password",
        data_dir=tmp_path / "agent",
        profile_dir=profile,
    )


@pytest.fixture(autouse=True)
def fake_computer(monkeypatch):
    """Two programs, one of them unknown to winget."""

    def export_packages(output_file: Path):
        output_file.write_text('{"Sources": []}')
        return {"MATLAB R2026b"}

    programs = [
        InstalledProgram("Git", "2.52", "Git Team"),
        InstalledProgram("MATLAB R2026b", "26.2", "MathWorks"),
    ]
    monkeypatch.setattr(recipe, "export_packages", export_packages)
    monkeypatch.setattr(recipe, "installed_programs", lambda: programs)


def read_manifest(config):
    path = config.data_dir / "respawn-recipe" / "manifest.json"
    return json.loads(path.read_text(encoding="utf-8"))


def test_manifest_follows_the_format(config):
    save_recipe(config)

    manifest = read_manifest(config)
    assert list(manifest) == [
        "formatVersion",
        "createdAt",
        "computerName",
        "windowsVersion",
        "wingetFile",
        "settings",
        "installedPrograms",
    ]
    assert manifest["formatVersion"] == 1
    assert manifest["wingetFile"] == "winget.json"
    assert manifest["installedPrograms"] == [
        {
            "name": "Git",
            "version": "2.52",
            "publisher": "Git Team",
            "inWinget": True,
        },
        {
            "name": "MATLAB R2026b",
            "version": "26.2",
            "publisher": "MathWorks",
            "inWinget": False,
        },
    ]
    assert manifest["settings"][1] == {
        "id": "vscode-settings",
        "name": "VS Code settings",
        "originalPath": r"%APPDATA%\Code\User\settings.json",
        "storedPath": "settings/vscode/settings.json",
    }


def test_existing_settings_are_copied(config):
    result = save_recipe(config)

    copy = result.folder / "settings" / "vscode" / "settings.json"
    assert copy.read_text() == '{"editor.fontSize": 14}'
    assert result.settings_saved == ("Git configuration", "VS Code settings")
    assert result.settings_missing == (
        "VS Code keyboard shortcuts",
        "Windows Terminal settings",
    )


def test_result_counts_programs(config):
    result = save_recipe(config)

    assert (result.programs_total, result.programs_manual) == (2, 1)


def test_new_recipe_replaces_the_old_one(config):
    save_recipe(config)
    (config.profile_dir / ".gitconfig").unlink()

    folder = save_recipe(config).folder

    assert not (folder / "settings" / "git").exists()
    assert [path.name for path in config.data_dir.iterdir()] == ["respawn-recipe"]


def test_failed_export_keeps_the_old_recipe(config, monkeypatch):
    save_recipe(config)
    old_manifest = read_manifest(config)

    def fail(output_file):
        raise WingetError("no connection")

    monkeypatch.setattr(recipe, "export_packages", fail)

    with pytest.raises(RecipeError, match="no connection"):
        save_recipe(config)
    assert read_manifest(config) == old_manifest


def test_missing_profile_folder_is_reported(config):
    config.profile_dir.rename(config.profile_dir.with_name("moved"))

    with pytest.raises(RecipeError, match="Profile folder does not exist"):
        save_recipe(config)
