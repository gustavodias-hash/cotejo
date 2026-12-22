"""Folder with the files that a person can change: profiles, .env and output."""

import sys
from pathlib import Path


def application_directory() -> Path:
    """Return the project folder or, in the packaged program, the one of the .exe."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


APPLICATION_DIRECTORY = application_directory()
