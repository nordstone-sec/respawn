"""Saves the recipe: what this computer consists of, for the recovery wizard."""

import json
import platform
import shutil
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path, PureWindowsPath
from typing import Any

from respawn_agent.config import Config
from respawn_agent.programs import InstalledProgram, installed_programs
from respawn_agent.winget import WingetError, export_packages

RECIPE_FOLDER = "respawn-recipe"
FORMAT_VERSION = 1
WINGET_FILE = "winget.json"

# Where Windows variables point, relative to the user's profile folder.
PROFILE_VARIABLES = {
    "%USERPROFILE%": "",
    "%APPDATA%": "AppData/Roaming",
    "%LOCALAPPDATA%": "AppData/Local",
}


class RecipeError(Exception):
    """The recipe could not be saved."""


@dataclass(frozen=True)
class SettingsFile:
    """A settings file worth keeping. The original path uses Windows variables."""

    id: str
    name: str
    original_path: str
    stored_path: str


SETTINGS_FILES = [
    SettingsFile(
        id="git-config",
        name="Git configuration",
        original_path=r"%USERPROFILE%\.gitconfig",
        stored_path="settings/git/.gitconfig",
    ),
    SettingsFile(
        id="vscode-settings",
        name="VS Code settings",
        original_path=r"%APPDATA%\Code\User\settings.json",
        stored_path="settings/vscode/settings.json",
    ),
    SettingsFile(
        id="vscode-keybindings",
        name="VS Code keyboard shortcuts",
        original_path=r"%APPDATA%\Code\User\keybindings.json",
        stored_path="settings/vscode/keybindings.json",
    ),
    SettingsFile(
        id="windows-terminal-settings",
        name="Windows Terminal settings",
        original_path=(
            r"%LOCALAPPDATA%\Packages\Microsoft.WindowsTerminal_8wekyb3d8bbwe"
            r"\LocalState\settings.json"
        ),
        stored_path="settings/windows-terminal/settings.json",
    ),
]


@dataclass(frozen=True)
class RecipeResult:
    """Summary of the saved recipe."""

    folder: Path
    programs_total: int
    programs_manual: int
    settings_saved: tuple[str, ...]
    settings_missing: tuple[str, ...]


def save_recipe(config: Config) -> RecipeResult:
    """Save a new recipe in the data folder, replacing the previous one."""
    if not config.profile_dir.is_dir():
        raise RecipeError(f"Profile folder does not exist: {config.profile_dir}")

    folder = config.data_dir / RECIPE_FOLDER
    # Build the recipe next to the old one, so an error does not destroy it.
    new_folder = config.data_dir / f"{RECIPE_FOLDER}.new"
    try:
        _remove_folder(new_folder)
        new_folder.mkdir(parents=True)
        result = _build_recipe(config.profile_dir, new_folder, folder)
        _remove_folder(folder)
        new_folder.rename(folder)
    except (OSError, WingetError) as error:
        raise RecipeError(str(error)) from error
    return result


def _build_recipe(
    profile_dir: Path, new_folder: Path, final_folder: Path
) -> RecipeResult:
    unavailable = export_packages(new_folder / WINGET_FILE)
    programs = [
        _describe_program(program, unavailable) for program in installed_programs()
    ]
    saved, missing = _copy_settings(profile_dir, new_folder)

    manifest = {
        "formatVersion": FORMAT_VERSION,
        "createdAt": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "computerName": platform.node(),
        "windowsVersion": platform.version(),
        "wingetFile": WINGET_FILE,
        "settings": [_describe_settings(settings) for settings in saved],
        "installedPrograms": programs,
    }
    text = json.dumps(manifest, ensure_ascii=False, indent=2)
    (new_folder / "manifest.json").write_text(text, encoding="utf-8")

    return RecipeResult(
        folder=final_folder,
        programs_total=len(programs),
        programs_manual=sum(not program["inWinget"] for program in programs),
        settings_saved=tuple(settings.name for settings in saved),
        settings_missing=tuple(settings.name for settings in missing),
    )


def _describe_program(
    program: InstalledProgram, unavailable: set[str]
) -> dict[str, Any]:
    return {
        "name": program.name,
        "version": program.version,
        "publisher": program.publisher,
        "inWinget": program.name not in unavailable,
    }


def _describe_settings(settings: SettingsFile) -> dict[str, str]:
    return {
        "id": settings.id,
        "name": settings.name,
        "originalPath": settings.original_path,
        "storedPath": settings.stored_path,
    }


def _copy_settings(
    profile_dir: Path, recipe_folder: Path
) -> tuple[list[SettingsFile], list[SettingsFile]]:
    """Copy the settings files that exist. Return the saved and missing ones."""
    saved = []
    missing = []
    for settings in SETTINGS_FILES:
        source = _locate(settings.original_path, profile_dir)
        if not source.is_file():
            missing.append(settings)
            continue
        target = recipe_folder / settings.stored_path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        saved.append(settings)
    return saved, missing


def _locate(original_path: str, profile_dir: Path) -> Path:
    """Turn a path with a Windows variable into a path in the profile folder."""
    variable, *parts = PureWindowsPath(original_path).parts
    return profile_dir.joinpath(PROFILE_VARIABLES[variable], *parts)


def _remove_folder(folder: Path) -> None:
    if folder.exists():
        shutil.rmtree(folder)
