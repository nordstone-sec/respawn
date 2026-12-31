"""Tests of running backups. restic is replaced with a fake, so no backup is made."""

import json
import subprocess
from pathlib import Path

import pytest

from respawn_agent import restic
from respawn_agent.config import Config
from respawn_agent.restic import BackupResult, ResticError

CONFIG = Config(
    folders=(Path("documents"), Path("photos")),
    exclude=("*.tmp", "node_modules"),
    repository="backups",
    password_file=Path("restic.password"),
    data_dir=Path("agent"),
    profile_dir=Path("profile"),
)

# Copied from the output of restic 0.20.0 and shortened.
SUMMARY = json.dumps(
    {
        "message_type": "summary",
        "files_new": 3,
        "files_changed": 1,
        "files_unmodified": 6,
        "data_added": 2094,
        "total_files_processed": 10,
        "total_duration": 0.86,
        "snapshot_id": "1459e6723739905f",
    }
)
LOCKED_FILE = json.dumps(
    {
        "message_type": "error",
        "error": {"message": "open notes.txt: permission denied"},
        "during": "archival",
        "item": "notes.txt",
    }
)


def exit_error(code, message):
    return json.dumps({"message_type": "exit_error", "code": code, "message": message})


@pytest.fixture
def fake_restic(monkeypatch):
    """Return a function that sets what the fake restic answers.

    The function returns a list to which every executed command is added.
    """

    def answer(returncode=0, stdout="", stderr=""):
        commands = []

        def run(command, **options):
            commands.append(command)
            return subprocess.CompletedProcess(command, returncode, stdout, stderr)

        monkeypatch.setattr(restic.subprocess, "run", run)
        return commands

    return answer


def test_backup_passes_settings_to_restic(fake_restic):
    commands = fake_restic(stdout=SUMMARY)

    restic.backup(CONFIG, CONFIG.folders)

    assert commands == [
        [
            *("restic", "backup", "--json", "--quiet"),
            *("--repo", "backups"),
            *("--password-file", "restic.password"),
            *("--exclude", "*.tmp"),
            *("--exclude", "node_modules"),
            *("documents", "photos"),
        ]
    ]


def test_backup_returns_summary(fake_restic):
    fake_restic(stdout=SUMMARY)

    assert restic.backup(CONFIG, CONFIG.folders) == BackupResult(
        snapshot_id="1459e6723739905f",
        files_new=3,
        files_changed=1,
        files_total=10,
        bytes_added=2094,
        duration_seconds=0.86,
        complete=True,
        warnings=(),
    )


def test_unreadable_files_make_backup_incomplete(fake_restic):
    stderr = "\n".join(
        ["photos does not exist, skipping", LOCKED_FILE, exit_error(3, "Warning")]
    )
    fake_restic(returncode=3, stdout=SUMMARY, stderr=stderr)

    result = restic.backup(CONFIG, CONFIG.folders)

    assert not result.complete
    assert result.warnings == (
        "photos does not exist, skipping",
        "open notes.txt: permission denied",
    )


def test_failed_backup_is_reported(fake_restic):
    fake_restic(returncode=12, stderr=exit_error(12, "Fatal: wrong password"))

    with pytest.raises(ResticError, match="Fatal: wrong password"):
        restic.backup(CONFIG, CONFIG.folders)


def test_missing_summary_is_reported(fake_restic):
    fake_restic(stdout="not json")

    with pytest.raises(ResticError, match="without a backup summary"):
        restic.backup(CONFIG, CONFIG.folders)


def test_missing_restic_is_reported(monkeypatch):
    def run(command, **options):
        raise FileNotFoundError

    monkeypatch.setattr(restic.subprocess, "run", run)

    with pytest.raises(ResticError, match="not installed"):
        restic.backup(CONFIG, CONFIG.folders)
