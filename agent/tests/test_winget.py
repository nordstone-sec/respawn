"""Tests of the winget export. winget is replaced with a fake."""

import subprocess
from pathlib import Path

import pytest

from respawn_agent import winget
from respawn_agent.winget import WingetError, export_packages

# Copied from the output of winget 1.30.
OUTPUT = """\
Installed package is not available from any source: MATLAB R2026b
Exported package requires license agreement to install: Steam
Installed package is not available from any source: Zdjęcia
"""


@pytest.fixture
def fake_winget(monkeypatch):
    """Return a function that sets what the fake winget does."""

    def answer(returncode=0, stdout="", creates_file=True):
        def run(command, **options):
            if creates_file:
                output_file = Path(command[command.index("--output") + 1])
                output_file.write_text("{}")
            return subprocess.CompletedProcess(command, returncode, stdout, "")

        monkeypatch.setattr(winget.subprocess, "run", run)

    return answer


def test_names_unknown_to_winget_are_returned(fake_winget, tmp_path):
    fake_winget(stdout=OUTPUT)

    names = export_packages(tmp_path / "winget.json")

    assert names == {"MATLAB R2026b", "Zdjęcia"}
    assert (tmp_path / "winget.json").is_file()


@pytest.mark.parametrize(("returncode", "creates_file"), [(1, True), (0, False)])
def test_failed_export_is_reported(fake_winget, tmp_path, returncode, creates_file):
    fake_winget(returncode, "No connection", creates_file)

    with pytest.raises(WingetError, match="No connection"):
        export_packages(tmp_path / "winget.json")


def test_missing_winget_is_reported(monkeypatch, tmp_path):
    def run(command, **options):
        raise FileNotFoundError

    monkeypatch.setattr(winget.subprocess, "run", run)

    with pytest.raises(WingetError, match="not installed"):
        export_packages(tmp_path / "winget.json")
