"""Opens a found document in the user's normal program for it."""

import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

from filefinder.readers import SUPPORTED_EXTENSIONS
from filefinder.scanner import ensure_inside

Launcher = Callable[[Path], None]


class CannotOpen(Exception):
    """The message is for people."""


def open_document(root: Path, path: Path, launch: Launcher) -> None:
    """Open a file only if it is a supported document really inside `root`.

    The index could be out of date, so everything is checked again here.
    """
    if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
        raise CannotOpen("FileFinder does not open this type of file.")
    try:
        ensure_inside(root, path)
        if not path.is_file():
            raise FileNotFoundError
    except FileNotFoundError as error:
        raise CannotOpen("This file was moved or deleted. Search again to update.") from error
    except OSError as error:
        raise CannotOpen("This file cannot be opened right now.") from error
    try:
        launch(path)
    except (OSError, subprocess.SubprocessError) as error:
        raise CannotOpen("No program on this computer could open this file.") from error


def open_with_default_program(path: Path) -> None:
    if sys.platform == "win32":
        os.startfile(path)  # noqa: S606 - checked by open_document
    elif sys.platform == "darwin":
        subprocess.run(["/usr/bin/open", str(path)], check=True, timeout=15)  # noqa: S603
    else:
        subprocess.run(["xdg-open", str(path)], check=True, timeout=15)  # noqa: S603, S607
