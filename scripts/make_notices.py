"""Collects the licences of everything inside the installed app.

Usage: uv run python scripts/make_notices.py <output file>
"""

import json
import re
import sys
from importlib.metadata import Distribution, PackageNotFoundError, distribution
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LICENCE_NAME = re.compile(r"(licen[cs]e|copying|notice|copyright)", re.IGNORECASE)

OTHER_PARTS = """\
Python (PSF-2.0), https://www.python.org
SQLite (public domain), https://www.sqlite.org
PDFium, inside pypdfium2 (BSD-3-Clause and others, listed under pypdfium2 below)
Microsoft Edge WebView2 SDK, inside pywebview (BSD-3-Clause, listed below)
Microsoft Visual C++ runtime (part of Windows development tools, free to pass on)
Tesseract (Apache-2.0) and Leptonica (BSD-2-Clause), inside tesserocr
paraphrase-multilingual-MiniLM-L12-v2 by sentence-transformers (Apache-2.0)
Tesseract language files "eng" and "msa" from tessdata_fast (Apache-2.0)
"""


def runtime_packages() -> list[Distribution]:
    """FileFinder's own needs, and what those need in turn."""
    found: dict[str, Distribution] = {}
    waiting = ["filefinder"]
    while waiting:
        name = re.sub(r"[-_.]+", "-", waiting.pop()).lower()
        if name in found:
            continue
        try:
            package = distribution(name)
        except PackageNotFoundError:
            continue  # only needed on another system
        found[name] = package
        for need in package.requires or []:
            if "extra ==" not in need:
                match = re.match(r"[A-Za-z0-9_.-]+", need)
                if match:
                    waiting.append(match[0])
    del found["filefinder"]
    return [found[name] for name in sorted(found)]


def python_notices() -> list[str]:
    parts = []
    for package in runtime_packages():
        info = package.metadata
        licence = info.get("License-Expression") or (info.get("License") or "").split("\n")[0]
        texts = [
            Path(str(package.locate_file(file))).read_text(encoding="utf-8", errors="replace")
            for file in package.files or []
            if LICENCE_NAME.search(file.name) and file.suffix not in (".py", ".pyc")
        ]
        parts.append(heading(f"{info['Name']} {package.version} ({licence})") + "\n".join(texts))
    return parts


def interface_notices() -> list[str]:
    parts = []
    for name in ("react", "react-dom", "scheduler"):
        folder = ROOT / "frontend" / "node_modules" / name
        info = json.loads((folder / "package.json").read_text(encoding="utf-8"))
        text = (folder / "LICENSE").read_text(encoding="utf-8")
        parts.append(heading(f"{name} {info['version']} ({info['license']})") + text)
    return parts


def heading(text: str) -> str:
    return f"\n{'=' * 78}\n{text}\n{'=' * 78}\n\n"


def main() -> None:
    target = Path(sys.argv[1])
    target.parent.mkdir(parents=True, exist_ok=True)
    own = (ROOT / "LICENSE").read_text(encoding="utf-8")
    # pywebview includes these files, but not their licence.
    webview2 = (ROOT / "installer" / "webview2-license.txt").read_text(encoding="utf-8")
    sections = [
        "FileFinder contains software and models made by others. Thank you to all of them.\n\n",
        OTHER_PARTS,
        heading("FileFinder (MIT)") + own,
        *python_notices(),
        heading("Microsoft Edge WebView2 SDK (BSD-3-Clause)") + webview2,
        *interface_notices(),
    ]
    target.write_text("".join(sections), encoding="utf-8")
    print(f"Collected {len(sections) - 2} licences in {target}")


if __name__ == "__main__":
    main()
