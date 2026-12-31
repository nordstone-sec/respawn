"""Tests of the backup history. Each test uses its own temporary database."""

from datetime import UTC, datetime, timedelta, timezone

import pytest

from respawn_agent.history import (
    BackupRun,
    HistoryError,
    RunStatus,
    latest_runs,
    save_run,
)

NOON = datetime(2026, 12, 30, 12, 0, tzinfo=UTC)


def test_saved_run_can_be_read(tmp_path):
    save_run(
        tmp_path,
        BackupRun(
            started_at=NOON,
            status=RunStatus.SUCCESS,
            snapshot_id="1459e672",
            files_new=3,
            files_changed=1,
            files_total=10,
            bytes_added=2094,
            duration_seconds=0.86,
        ),
    )

    [run] = latest_runs(tmp_path, limit=10)

    assert run.started_at == NOON
    assert run.status is RunStatus.SUCCESS
    assert run.snapshot_id == "1459e672"
    assert (run.files_new, run.files_changed, run.files_total) == (3, 1, 10)
    assert (run.bytes_added, run.duration_seconds) == (2094, 0.86)
    assert run.message is None


def test_time_is_converted_to_utc(tmp_path):
    warsaw_time = datetime(2026, 12, 30, 13, 0, tzinfo=timezone(timedelta(hours=1)))
    save_run(tmp_path, BackupRun(started_at=warsaw_time, status=RunStatus.FAILED))

    [run] = latest_runs(tmp_path, limit=10)

    assert run.started_at == NOON
    assert run.started_at.tzinfo is UTC


def test_latest_runs_are_first_and_limited(tmp_path):
    for message in ("first", "second", "third"):
        save_run(
            tmp_path,
            BackupRun(started_at=NOON, status=RunStatus.FAILED, message=message),
        )

    runs = latest_runs(tmp_path, limit=2)

    assert [run.message for run in runs] == ["third", "second"]


def test_history_is_empty_at_first(tmp_path):
    assert latest_runs(tmp_path / "new" / "folder", limit=10) == []


def test_unusable_data_folder_is_reported(tmp_path):
    file = tmp_path / "file"
    file.write_text("not a folder")

    with pytest.raises(HistoryError, match="Cannot use"):
        latest_runs(file, limit=10)
