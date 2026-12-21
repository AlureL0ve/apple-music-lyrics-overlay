"""Where the program keeps its files.

Running from source: the project folder.
Packaged with PyInstaller: the folder that contains the executable, so the
cache folder stays beside the program instead of in a temporary folder.
"""
from __future__ import annotations

import sys
from pathlib import Path


def app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent
