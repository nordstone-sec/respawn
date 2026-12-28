"""Checks that the package is installed and importable."""

import respawn_agent


def test_package_exposes_its_version():
    assert respawn_agent.__version__ == "0.1.0"
