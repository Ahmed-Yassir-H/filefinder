# Recipe for PyInstaller. Run it through scripts/build_app.py.

import sys
from pathlib import Path

ROOT = Path(SPECPATH).parent
sys.path.insert(0, str(ROOT / "src"))

from filefinder import __version__
from filefinder.models import DEFAULT_MODEL, OCR_LANGUAGES

data = [
    (str(ROOT / "frontend" / "dist"), "frontend/dist"),
    (str(ROOT / "build" / "THIRD_PARTY_NOTICES.txt"), "."),
    (str(ROOT / "LICENSE"), "."),
]
data += [
    (str(DEFAULT_MODEL.folder() / file.name), f"models/{DEFAULT_MODEL.id}")
    for file in DEFAULT_MODEL.files
]
data += [(str(ROOT / "models" / "tessdata" / file.name), "models/tessdata") for file in OCR_LANGUAGES]

analysis = Analysis(
    [str(ROOT / "installer" / "start.py")],
    pathex=[str(ROOT / "src")],
    datas=data,
    hiddenimports=["tesserocr"],
    # Only needed to download models, which the app never does.
    excludes=["huggingface_hub", "hf_xet", "tkinter", "pytest", "PyInstaller"],
)
if sys.platform == "win32":
    from PyInstaller.utils.win32 import versioninfo as win

    numbers = (*(int(part) for part in __version__.split(".")), 0)
    details = {
        "ProductName": "FileFinder",
        "ProductVersion": __version__,
        "FileDescription": "FileFinder",
        "FileVersion": __version__,
        "InternalName": "FileFinder",
        "OriginalFilename": "FileFinder.exe",
        "LegalCopyright": "MIT License",
    }
    version = win.VSVersionInfo(
        ffi=win.FixedFileInfo(filevers=numbers, prodvers=numbers),
        kids=[
            win.StringFileInfo(
                [win.StringTable("040904B0", [win.StringStruct(*item) for item in details.items()])]
            ),
            win.VarFileInfo([win.VarStruct("Translation", [0x409, 1200])]),
        ],
    )
else:
    version = None
program = EXE(
    PYZ(analysis.pure),
    analysis.scripts,
    exclude_binaries=True,
    name="FileFinder",
    icon=str(ROOT / "installer" / ("icon.icns" if sys.platform == "darwin" else "icon.ico")),
    console=False,
    version=version,
    upx=False,
)
folder = COLLECT(program, analysis.binaries, analysis.datas, name="FileFinder", upx=False)

if sys.platform == "darwin":
    app = BUNDLE(
        folder,
        name="FileFinder.app",
        icon=str(ROOT / "installer" / "icon.icns"),
        bundle_identifier="app.filefinder.desktop",
        version=__version__,
        info_plist={"NSHighResolutionCapable": True, "LSMinimumSystemVersion": "15.0"},
    )
