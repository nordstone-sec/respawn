"""Lists installed programs, like the "Installed apps" page in Windows Settings."""

import winreg
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import Any

UNINSTALL_KEY = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"

# Windows keeps 64-bit, 32-bit and single-user programs in separate places.
LOCATIONS = [
    (winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_64KEY),
    (winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_32KEY),
    (winreg.HKEY_CURRENT_USER, 0),
]
VALUE_NAMES = [
    "DisplayName",
    "DisplayVersion",
    "Publisher",
    "SystemComponent",
    "ParentKeyName",
]


@dataclass(frozen=True)
class InstalledProgram:
    """One program. Version and publisher are empty if the program has none."""

    name: str
    version: str
    publisher: str


def installed_programs() -> list[InstalledProgram]:
    """Return the programs installed on this computer, sorted by name."""
    return _select_programs(_registry_entries())


def _select_programs(entries: Iterable[dict[str, Any]]) -> list[InstalledProgram]:
    """Skip entries that Windows hides from the user, and repeated programs."""
    programs = set()
    for entry in entries:
        name = _text(entry, "DisplayName")
        is_system_part = entry.get("SystemComponent") == 1
        is_update = bool(entry.get("ParentKeyName"))
        if name and not is_system_part and not is_update:
            programs.add(
                InstalledProgram(
                    name=name,
                    version=_text(entry, "DisplayVersion"),
                    publisher=_text(entry, "Publisher"),
                )
            )
    return sorted(programs, key=lambda program: (program.name.lower(), program.version))


def _text(entry: dict[str, Any], value_name: str) -> str:
    return str(entry.get(value_name) or "").strip()


def _registry_entries() -> Iterator[dict[str, Any]]:
    """Read the values of every program from all registry locations."""
    for root, view in LOCATIONS:
        try:
            uninstall = winreg.OpenKey(root, UNINSTALL_KEY, 0, winreg.KEY_READ | view)
        except FileNotFoundError:
            continue
        with uninstall:
            subkey_count = winreg.QueryInfoKey(uninstall)[0]
            for index in range(subkey_count):
                subkey_name = winreg.EnumKey(uninstall, index)
                with winreg.OpenKey(uninstall, subkey_name) as subkey:
                    yield _read_values(subkey)


def _read_values(key: winreg.HKEYType) -> dict[str, Any]:
    """Read the values we need. A program does not have to define all of them."""
    values = {}
    for name in VALUE_NAMES:
        try:
            values[name] = winreg.QueryValueEx(key, name)[0]
        except FileNotFoundError:
            pass
    return values
