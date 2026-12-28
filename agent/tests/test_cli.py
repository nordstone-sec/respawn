"""Tests of the respawn-agent command line."""

import pytest

from respawn_agent.cli import main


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
