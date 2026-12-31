"""Where FileFinder keeps its own data. Never inside the user's documents."""

import os
import sys
from pathlib import Path


def data_dir() -> Path:
    """The app's own folder. FILEFINDER_DATA_DIR overrides it for development."""
    override = os.environ.get("FILEFINDER_DATA_DIR")
    if override:
        return Path(override).resolve()
    if sys.platform == "win32":
        local = os.environ.get("LOCALAPPDATA")
        base = Path(local) if local else Path.home() / "AppData" / "Local"
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return base / "FileFinder"
