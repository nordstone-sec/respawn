"""Command line of the agent: respawn-agent <command>."""

import argparse
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from respawn_agent import __version__, restic
from respawn_agent.config import Config, ConfigError, load_config
from respawn_agent.history import (
    BackupRun,
    HistoryError,
    RunStatus,
    latest_runs,
    save_run,
)
from respawn_agent.recipe import RECIPE_FOLDER, RecipeError, save_recipe

HISTORY_LIMIT = 10


def main(argv: Sequence[str] | None = None) -> int:
    """Run one command and return the exit code (0 means success)."""
    args = _build_parser().parse_args(argv)
    try:
        config = load_config(args.config)
    except ConfigError as error:
        print(f"Configuration error: {error}", file=sys.stderr)
        return 1
    return args.run(config)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="respawn-agent", description="Backup agent for Respawn."
    )
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("config.toml"),
        help="configuration file (default: config.toml in the current folder)",
    )
    commands = parser.add_subparsers(title="commands", metavar="command", required=True)

    check = commands.add_parser(
        "check-config", help="check the configuration file and show the settings"
    )
    check.set_defaults(run=_check_config)

    run = commands.add_parser("run", help="save the recipe, then make a backup")
    run.set_defaults(run=_run)

    backup = commands.add_parser("backup", help="back up the configured folders")
    backup.set_defaults(run=_backup)

    recipe = commands.add_parser(
        "recipe", help="save the list of programs and the settings files"
    )
    recipe.set_defaults(run=_save_recipe)

    history = commands.add_parser(
        "history", help=f"show the last {HISTORY_LIMIT} backup runs"
    )
    history.set_defaults(run=_show_history)
    return parser


def _check_config(config: Config) -> int:
    print("Configuration is valid.")
    print(f"Folders:       {', '.join(str(folder) for folder in config.folders)}")
    print(f"Exclude:       {', '.join(config.exclude) or '(nothing)'}")
    print(f"Repository:    {config.repository}")
    print(f"Password file: {config.password_file}")
    print(f"Data folder:   {config.data_dir}")
    print(f"User profile:  {config.profile_dir}")
    return 0


def _run(config: Config) -> int:
    recipe_code = _save_recipe(config)
    # Data matters more than the recipe, so back it up even without a new recipe.
    backup_code = _backup(config)
    return backup_code or recipe_code


def _backup(config: Config) -> int:
    run = BackupRun(started_at=datetime.now(UTC))
    exit_code = _make_backup(config, run)
    try:
        save_run(config.data_dir, run)
    except HistoryError as error:
        print(f"History was not saved: {error}", file=sys.stderr)
        return exit_code or 1
    return exit_code


def _make_backup(config: Config, run: BackupRun) -> int:
    """Make a backup, show its result and write it down in the run."""
    try:
        result = restic.backup(config, _folders_to_back_up(config))
    except restic.ResticError as error:
        run.status = RunStatus.FAILED
        run.message = str(error)
        print(f"Backup failed: {error}", file=sys.stderr)
        return 1

    run.status = RunStatus.SUCCESS
    run.snapshot_id = result.snapshot_id
    run.files_new = result.files_new
    run.files_changed = result.files_changed
    run.files_total = result.files_total
    run.bytes_added = result.bytes_added
    run.duration_seconds = result.duration_seconds

    print(f"Backup saved: {result.snapshot_id[:8]}")
    print(
        f"Files: {result.files_total} total, "
        f"{result.files_new} new, {result.files_changed} changed"
    )
    print(f"Added: {result.bytes_added} bytes in {result.duration_seconds:.1f} s")
    if result.complete:
        return 0

    run.status = RunStatus.INCOMPLETE
    run.message = "\n".join(result.warnings)
    print("Backup is incomplete, some files were skipped:", file=sys.stderr)
    for warning in result.warnings:
        print(f"  {warning}", file=sys.stderr)
    return restic.INCOMPLETE_BACKUP


def _folders_to_back_up(config: Config) -> list[Path]:
    """Return the configured folders and the recipe, if it was saved before."""
    folders = list(config.folders)
    recipe_folder = config.data_dir / RECIPE_FOLDER
    if recipe_folder.is_dir():
        folders.append(recipe_folder)
    return folders


def _save_recipe(config: Config) -> int:
    try:
        result = save_recipe(config)
    except RecipeError as error:
        print(f"Recipe failed: {error}", file=sys.stderr)
        return 1

    print(f"Recipe saved: {result.folder}")
    print(
        f"Programs: {result.programs_total} total, "
        f"{result.programs_manual} to install manually"
    )
    print(f"Settings saved: {', '.join(result.settings_saved) or '(nothing)'}")
    if result.settings_missing:
        print(f"Settings not found: {', '.join(result.settings_missing)}")
    return 0


def _show_history(config: Config) -> int:
    try:
        runs = latest_runs(config.data_dir, HISTORY_LIMIT)
    except HistoryError as error:
        print(f"History error: {error}", file=sys.stderr)
        return 1

    if not runs:
        print("No backups yet.")
    for run in runs:
        local_time = run.started_at.astimezone().strftime("%Y-%m-%d %H:%M")
        if run.snapshot_id:
            details = run.snapshot_id[:8]
        else:
            details = (run.message or "").partition("\n")[0]
        print(f"{local_time}  {run.status:<10}  {details}")
    return 0
