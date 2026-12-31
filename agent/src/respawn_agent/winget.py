"""Exports the list of packages that winget can install again."""

import subprocess
from pathlib import Path

# winget.json has only package identifiers. The names of programs that winget
# cannot install appear only in these messages, which follow winget's language.
NOT_AVAILABLE = "Installed package is not available from any source: "


class WingetError(Exception):
    """winget could not be started or did not export the packages."""


def export_packages(output_file: Path) -> set[str]:
    """Save the package list and return names of programs unknown to winget."""
    command = ["winget", "export", "--output", str(output_file)]
    command += ["--accept-source-agreements", "--disable-interactivity"]
    try:
        process = subprocess.run(
            command,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    except FileNotFoundError as error:
        raise WingetError("winget is not installed or not on PATH") from error

    if process.returncode != 0 or not output_file.is_file():
        details = process.stdout.strip() or process.stderr.strip()
        raise WingetError(f"winget export failed ({process.returncode}): {details}")
    return _unavailable_names(process.stdout)


def _unavailable_names(output: str) -> set[str]:
    names = set()
    for line in output.splitlines():
        _, message, name = line.partition(NOT_AVAILABLE)
        if message:
            names.add(name.strip())
    return names
