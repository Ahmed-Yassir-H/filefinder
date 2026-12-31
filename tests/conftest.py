"""Shared test tools. Tests only use fake files, inside temporary folders."""

import sys
from pathlib import Path

import pytest

from filefinder.store import Store

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    return tmp_path.resolve() / "data"


@pytest.fixture
def docs(tmp_path: Path) -> Path:
    folder = tmp_path.resolve() / "docs"
    folder.mkdir()
    return folder


@pytest.fixture
def store(data_dir: Path) -> Store:
    return Store(data_dir / "index.db")
