"""Shared test tools. Tests only use fake files, inside temporary folders."""

import re
import sys
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pytest

from filefinder.embedder import Vectors
from filefinder.store import Store

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))


class FakeEmbedder:
    """A tiny pretend model that knows a few topics, so tests are fast and exact."""

    id = "fake"
    topics = (
        {"car", "motor", "vehicle", "kereta"},
        {"insurance", "cover", "insurans"},
        {"dog", "pets", "animal"},
        {"bread", "flour", "bake"},
    )

    def embed_passages(self, texts: Sequence[str]) -> Vectors:
        vectors = np.zeros((len(texts), len(self.topics) + 1), dtype=np.float32)
        for row, text in enumerate(texts):
            words = set(re.findall(r"\w+", text.lower()))
            vectors[row, :-1] = [len(words & topic) for topic in self.topics]
            if not vectors[row].any():
                vectors[row, -1] = 1  # about something else
        return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)

    def embed_query(self, text: str) -> Vectors:
        vector: Vectors = self.embed_passages([text])[0]
        if vector[-1]:
            vector = np.zeros_like(vector)
        return vector


@pytest.fixture
def embedder() -> FakeEmbedder:
    return FakeEmbedder()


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
