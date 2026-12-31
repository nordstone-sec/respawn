"""Runs restic and translates its output into Python objects."""

import json
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from respawn_agent.config import Config

# restic exit code: the backup was saved, but some files could not be read.
INCOMPLETE_BACKUP = 3


class ResticError(Exception):
    """restic could not be started or did not create a backup."""


@dataclass(frozen=True)
class BackupResult:
    """Summary of one saved backup."""

    snapshot_id: str
    files_new: int
    files_changed: int
    files_total: int
    bytes_added: int
    duration_seconds: float
    complete: bool
    warnings: tuple[str, ...]


def backup(config: Config, folders: Sequence[Path]) -> BackupResult:
    """Back up the folders to the restic repository."""
    process = _run_restic(_backup_command(config, folders))
    warnings, final_error = _read_messages(process.stderr)

    if process.returncode not in (0, INCOMPLETE_BACKUP):
        details = [*warnings, final_error or f"exit code {process.returncode}"]
        raise ResticError("\n".join(details))

    summary = _read_summary(process.stdout)
    return BackupResult(
        snapshot_id=summary["snapshot_id"],
        files_new=summary["files_new"],
        files_changed=summary["files_changed"],
        files_total=summary["total_files_processed"],
        bytes_added=summary["data_added"],
        duration_seconds=summary["total_duration"],
        complete=process.returncode == 0,
        warnings=tuple(warnings),
    )


def _backup_command(config: Config, folders: Sequence[Path]) -> list[str]:
    command = ["restic", "backup", "--json", "--quiet"]
    command += ["--repo", config.repository]
    command += ["--password-file", str(config.password_file)]
    for pattern in config.exclude:
        command += ["--exclude", pattern]
    return command + [str(folder) for folder in folders]


def _run_restic(command: list[str]) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            command,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except FileNotFoundError as error:
        raise ResticError("restic is not installed or not on PATH") from error


def _read_messages(stderr: str) -> tuple[list[str], str | None]:
    """Split restic's error output into warnings and the final error."""
    warnings = []
    final_error = None
    for line in stderr.splitlines():
        message = _parse_json(line)
        match message.get("message_type"):
            case "exit_error":
                final_error = message["message"]
            case "error":
                warnings.append(message["error"]["message"])
            case _ if line.strip():
                # restic prints some warnings as plain text, even with --json.
                warnings.append(line.strip())
    return warnings, final_error


def _read_summary(stdout: str) -> dict[str, Any]:
    for line in stdout.splitlines():
        message = _parse_json(line)
        if message.get("message_type") == "summary":
            return message
    raise ResticError("restic finished without a backup summary")


def _parse_json(line: str) -> dict[str, Any]:
    """Return the JSON object from the line, or an empty one if there is none."""
    try:
        value = json.loads(line)
    except json.JSONDecodeError:
        return {}
    return value if isinstance(value, dict) else {}
