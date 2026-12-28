"""Command line of the agent: respawn-agent <command>."""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from respawn_agent import __version__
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
    return parser


def _check_config(config: Config) -> int:
    print("Configuration is valid.")
    print(f"Folders:       {', '.join(str(folder) for folder in config.folders)}")
    print(f"Exclude:       {', '.join(config.exclude) or '(nothing)'}")
    print(f"Repository:    {config.repository}")
    print(f"Password file: {config.password_file}")
    print(f"Data folder:   {config.data_dir}")
    return 0
