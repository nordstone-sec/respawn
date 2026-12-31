"""Tests of the respawn-agent command line."""

from pathlib import Path

import pytest

from respawn_agent import cli, restic
from respawn_agent.cli import main
from respawn_agent.history import RunStatus, latest_runs
from respawn_agent.recipe import RecipeError, RecipeResult
from respawn_agent.restic import BackupResult, ResticError


@pytest.fixture
def config_file(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text(
        f"""
[backup]
folders = ['{tmp_path / "data"}']

[restic]
repository = '{tmp_path / "backups"}'
password_file = '{tmp_path / "restic.password"}'

[agent]
data_dir = '{tmp_path / "agent"}'

[recipe]
profile_dir = '{tmp_path / "profile"}'
""",
        encoding="utf-8",
    )
    return path


def test_check_config_shows_settings(config_file, tmp_path, capsys):
    exit_code = main(["--config", str(config_file), "check-config"])

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "Configuration is valid." in output
    assert str(tmp_path / "data") in output
    assert "(nothing)" in output


def test_config_is_read_from_current_folder_by_default(config_file, monkeypatch):
    monkeypatch.chdir(config_file.parent)

    assert main(["check-config"]) == 0


def test_configuration_error_is_reported(tmp_path, capsys):
    exit_code = main(["--config", str(tmp_path / "missing.toml"), "check-config"])

    captured = capsys.readouterr()
    assert exit_code == 1
    assert "Configuration error: Cannot read" in captured.err
    assert captured.out == ""


def test_command_is_required(capsys):
    with pytest.raises(SystemExit) as error:
        main([])

    assert error.value.code == 2
    assert "command" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("complete", "warnings", "expected_code", "expected_status"),
    [
        (True, (), 0, RunStatus.SUCCESS),
        (False, ("notes.txt is locked",), 3, RunStatus.INCOMPLETE),
    ],
)
def test_backup_shows_and_saves_result(
    config_file,
    tmp_path,
    monkeypatch,
    capsys,
    complete,
    warnings,
    expected_code,
    expected_status,
):
    result = BackupResult(
        snapshot_id="1459e6723739905f",
        files_new=3,
        files_changed=1,
        files_total=10,
        bytes_added=2094,
        duration_seconds=0.86,
        complete=complete,
        warnings=warnings,
    )
    monkeypatch.setattr(restic, "backup", lambda config, folders: result)

    exit_code = main(["--config", str(config_file), "backup"])

    captured = capsys.readouterr()
    assert exit_code == expected_code
    assert "Backup saved: 1459e672" in captured.out
    assert ("notes.txt is locked" in captured.err) is not complete
    [run] = latest_runs(tmp_path / "agent", limit=10)
    assert run.status is expected_status
    assert run.snapshot_id == "1459e6723739905f"


def test_backup_error_is_reported_and_saved(
    config_file, tmp_path, monkeypatch, capsys
):
    def fail(config, folders):
        raise ResticError("wrong password")

    monkeypatch.setattr(restic, "backup", fail)

    exit_code = main(["--config", str(config_file), "backup"])

    assert exit_code == 1
    assert "Backup failed: wrong password" in capsys.readouterr().err
    [run] = latest_runs(tmp_path / "agent", limit=10)
    assert run.status is RunStatus.FAILED
    assert run.message == "wrong password"


def test_unsaved_history_is_reported(config_file, tmp_path, monkeypatch, capsys):
    (tmp_path / "agent").write_text("a file blocks the data folder")
    result = BackupResult("1459e6723739905f", 3, 1, 10, 2094, 0.86, True, ())
    monkeypatch.setattr(restic, "backup", lambda config, folders: result)

    exit_code = main(["--config", str(config_file), "backup"])

    captured = capsys.readouterr()
    assert exit_code == 1
    assert "Backup saved: 1459e672" in captured.out
    assert "History was not saved" in captured.err


def test_history_shows_runs(config_file, monkeypatch, capsys):
    def fail(config, folders):
        raise ResticError("wrong password")

    monkeypatch.setattr(restic, "backup", fail)
    main(["--config", str(config_file), "backup"])
    capsys.readouterr()

    exit_code = main(["--config", str(config_file), "history"])

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "failed" in output
    assert "wrong password" in output


def test_empty_history_is_reported(config_file, capsys):
    assert main(["--config", str(config_file), "history"]) == 0
    assert "No backups yet." in capsys.readouterr().out


def test_recipe_shows_result(config_file, monkeypatch, capsys):
    result = RecipeResult(
        folder=Path("respawn-recipe"),
        programs_total=40,
        programs_manual=6,
        settings_saved=("Git configuration",),
        settings_missing=("VS Code settings",),
    )
    monkeypatch.setattr(cli, "save_recipe", lambda config: result)

    exit_code = main(["--config", str(config_file), "recipe"])

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "Programs: 40 total, 6 to install manually" in output
    assert "Settings saved: Git configuration" in output
    assert "Settings not found: VS Code settings" in output


def test_recipe_error_is_reported(config_file, monkeypatch, capsys):
    def fail(config):
        raise RecipeError("no connection")

    monkeypatch.setattr(cli, "save_recipe", fail)

    exit_code = main(["--config", str(config_file), "recipe"])

    assert exit_code == 1
    assert "Recipe failed: no connection" in capsys.readouterr().err


@pytest.fixture
def executed(monkeypatch):
    """Replace the recipe and the backup, and record what was executed."""
    steps = []

    def save_recipe(config):
        steps.append("recipe")
        folder = config.data_dir / "respawn-recipe"
        folder.mkdir(parents=True)
        return RecipeResult(folder, 2, 1, (), ())

    def backup(config, folders):
        steps.append([folder.name for folder in folders])
        return BackupResult("1459e6723739905f", 3, 1, 10, 2094, 0.86, True, ())

    monkeypatch.setattr(cli, "save_recipe", save_recipe)
    monkeypatch.setattr(restic, "backup", backup)
    return steps


def test_run_backs_up_folders_with_new_recipe(config_file, executed):
    assert main(["--config", str(config_file), "run"]) == 0
    assert executed == ["recipe", ["data", "respawn-recipe"]]


def test_backup_without_recipe_has_only_folders(config_file, executed):
    assert main(["--config", str(config_file), "backup"]) == 0
    assert executed == [["data"]]


def test_failed_recipe_does_not_stop_backup(config_file, executed, monkeypatch, capsys):
    def fail(config):
        raise RecipeError("no connection")

    monkeypatch.setattr(cli, "save_recipe", fail)

    assert main(["--config", str(config_file), "run"]) == 1
    assert executed == [["data"]]
    assert "Recipe failed: no connection" in capsys.readouterr().err
