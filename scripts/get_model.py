"""Downloads the model for searching by meaning. Needs the internet once.

Usage: uv run python scripts/get_model.py [--all]
"""

import argparse
import hashlib
import urllib.request
from pathlib import Path

from filefinder.models import CANDIDATES, DEFAULT_MODEL, MODELS_DIR, Model, ModelFile


def fingerprint(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def download(model: Model, file: ModelFile) -> None:
    target = model.folder() / file.name
    if target.is_file() and fingerprint(target) == file.sha256:
        print(f"Already here: {model.id}/{file.name}", flush=True)
        return
    url = f"https://huggingface.co/{model.repository}/resolve/{model.revision}/{file.source}"
    print(f"Downloading {model.id}/{file.name} ({file.size} MB)...", flush=True)
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(".part")
    request = urllib.request.Request(url, headers={"User-Agent": "generic-client"})
    with urllib.request.urlopen(request, timeout=60) as source, partial.open("wb") as output:  # noqa: S310
        while block := source.read(1024 * 1024):
            output.write(block)
    if fingerprint(partial) != file.sha256:
        partial.unlink()
        raise SystemExit(f"{file.name} is not the expected file, so it was thrown away. Try again.")
    partial.replace(target)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--all", action="store_true", help="also get the models used to compare")
    models = CANDIDATES if parser.parse_args().all else (DEFAULT_MODEL,)
    for model in models:
        for file in model.files:
            download(model, file)
    print(f"Ready in {MODELS_DIR}")


if __name__ == "__main__":
    main()
