"""Tests of listing installed programs."""

import pytest

from respawn_agent import programs
from respawn_agent.programs import InstalledProgram, installed_programs


@pytest.fixture
def fake_registry(monkeypatch):
    """Return a function that sets which entries the registry contains."""

    def set_entries(*entries):
        monkeypatch.setattr(programs, "_registry_entries", lambda: iter(entries))

    return set_entries


def test_programs_are_sorted_by_name(fake_registry):
    fake_registry(
        {"DisplayName": "VLC", "DisplayVersion": "3.0", "Publisher": "VideoLAN"},
        {"DisplayName": "git", "DisplayVersion": "2.52", "Publisher": "Git Team"},
    )

    assert installed_programs() == [
        InstalledProgram("git", "2.52", "Git Team"),
        InstalledProgram("VLC", "3.0", "VideoLAN"),
    ]


def test_missing_version_and_publisher_are_empty(fake_registry):
    fake_registry({"DisplayName": "Old Game"})

    assert installed_programs() == [InstalledProgram("Old Game", "", "")]


def test_repeated_program_is_listed_once(fake_registry):
    entry = {"DisplayName": "Git", "DisplayVersion": "2.52", "Publisher": "Git Team"}
    fake_registry(entry, entry)

    assert len(installed_programs()) == 1


@pytest.mark.parametrize(
    "entry",
    [
        {},
        {"DisplayName": "  "},
        {"DisplayName": "Driver part", "SystemComponent": 1},
        {"DisplayName": "Security Update", "ParentKeyName": "Office"},
    ],
)
def test_hidden_entry_is_skipped(fake_registry, entry):
    fake_registry(entry)

    assert installed_programs() == []


def test_real_registry_can_be_read():
    """Only reads. Every Windows computer has at least one program."""
    found = installed_programs()

    assert found
    assert all(program.name for program in found)
