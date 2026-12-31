"""Builds the app that people install. Run it on the system it is meant for.

Usage: uv run --group build python scripts/build_app.py
Windows needs NSIS (https://nsis.sourceforge.io). The Mac tools come with macOS.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

from filefinder import __version__
from filefinder.models import DEFAULT_MODEL, ocr_is_installed

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
OUTPUT = ROOT / "dist"


def run(*command: str | Path, folder: Path = ROOT) -> None:
    print(">", " ".join(Path(part).name if Path(part).exists() else str(part) for part in command))
    subprocess.run([str(part) for part in command], cwd=folder, check=True)


def find_nsis() -> str:
    places = [os.environ.get(name, "") for name in ("ProgramFiles(x86)", "ProgramFiles")]
    for place in places:
        program = Path(place) / "NSIS" / "makensis.exe"
        if program.is_file():
            return str(program)
    found = shutil.which("makensis")
    if found is None:
        raise SystemExit("NSIS was not found. Install it from https://nsis.sourceforge.io")
    return found


def build_app() -> None:
    run(sys.executable, ROOT / "scripts" / "make_notices.py", BUILD / "THIRD_PARTY_NOTICES.txt")
    run(
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--log-level=WARN",
        f"--workpath={BUILD / 'pyinstaller'}",
        f"--distpath={OUTPUT}",
        ROOT / "installer" / "filefinder.spec",
    )


def built_program() -> Path:
    if sys.platform == "darwin":
        return OUTPUT / "FileFinder.app" / "Contents" / "MacOS" / "FileFinder"
    return OUTPUT / "FileFinder" / "FileFinder.exe"


def check_details() -> None:
    """Windows shows these details, and a signing service checks them."""
    if sys.platform != "win32":
        return
    from PyInstaller.utils.win32.versioninfo import read_version_info_from_executable

    details = str(read_version_info_from_executable(str(built_program())))
    for name, value in (("ProductName", "FileFinder"), ("ProductVersion", __version__)):
        if f"StringStruct('{name}', '{value}')" not in details:
            raise SystemExit(f"FileFinder.exe does not say {name} {value}")


def test_app() -> None:
    """Run the tests of the real app again, on the program that was just built."""
    environment = {**os.environ, "FILEFINDER_PROGRAM": str(built_program())}
    subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "tests/test_real_app.py"],
        cwd=ROOT,
        env=environment,
        check=True,
    )


def make_installer() -> Path:
    if sys.platform == "darwin":
        target = OUTPUT / f"FileFinder-{__version__}-mac.dmg"
        target.unlink(missing_ok=True)
        folder = BUILD / "dmg"
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True)
        run("ditto", OUTPUT / "FileFinder.app", folder / "FileFinder.app")
        # People install it by dragging the app onto this link.
        (folder / "Applications").symlink_to("/Applications")
        run("hdiutil", "create", "-volname", "FileFinder", "-srcfolder", folder, target)
        return target
    target = OUTPUT / f"FileFinder-{__version__}-windows-setup.exe"
    run(
        find_nsis(),
        "-V2",
        f"-DVERSION={__version__}",
        f"-DAPP={OUTPUT / 'FileFinder'}",
        f"-DOUTPUT={target}",
        "installer.nsi",
        folder=ROOT / "installer",
    )
    return target


def main() -> None:
    if sys.platform not in ("win32", "darwin"):
        raise SystemExit("Installers are made only for Windows and Mac.")
    if not (ROOT / "frontend" / "dist" / "index.html").is_file():
        raise SystemExit("Build the interface first: npm --prefix frontend run build")
    if not (DEFAULT_MODEL.is_installed() and ocr_is_installed()):
        raise SystemExit("Get the models first: uv run python scripts/get_model.py")
    build_app()
    check_details()
    test_app()
    installer = make_installer()
    print(f"Ready: {installer} ({installer.stat().st_size / 1_000_000:.0f} MB)")


if __name__ == "__main__":
    main()
