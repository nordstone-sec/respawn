"""Command line of the agent: respawn-agent <command>."""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from respawn_agent import __version__, restic
from respawn_agent.config import Config, ConfigError, load_config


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

    backup = commands.add_parser("backup", help="back up the configured folders")
    backup.set_defaults(run=_backup)
    return parser


def _check_config(config: Config) -> int:
    print("Configuration is valid.")
    print(f"Folders:       {', '.join(str(folder) for folder in config.folders)}")
    print(f"Exclude:       {', '.join(config.exclude) or '(nothing)'}")
    print(f"Repository:    {config.repository}")
    print(f"Password file: {config.password_file}")
    print(f"Data folder:   {config.data_dir}")
    return 0


def _backup(config: Config) -> int:
    try:
        result = restic.backup(config)
    except restic.ResticError as error:
        print(f"Backup failed: {error}", file=sys.stderr)
        return 1

    print(f"Backup saved: {result.snapshot_id[:8]}")
    print(
        f"Files: {result.files_total} total, "
        f"{result.files_new} new, {result.files_changed} changed"
    )
    print(f"Added: {result.bytes_added} bytes in {result.duration_seconds:.1f} s")
    if result.complete:
        return 0

    print("Backup is incomplete, some files were skipped:", file=sys.stderr)
    for warning in result.warnings:
        print(f"  {warning}", file=sys.stderr)
    return restic.INCOMPLETE_BACKUP
