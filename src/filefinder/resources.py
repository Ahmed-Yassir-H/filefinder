"""Where to find files that belong to the app, in the source folder or once installed."""

import sys
from pathlib import Path

# PyInstaller unpacks the app's files here. From source, this is the project folder.
ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))

INTERFACE_DIR = ROOT / "frontend" / "dist"
MODELS_DIR = ROOT / "models"


def is_installed_app() -> bool:
    return hasattr(sys, "_MEIPASS")
