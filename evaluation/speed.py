"""Measures speed with a large index. Every document is invented.

Usage: uv run python evaluation/speed.py
"""

import random
import statistics
import sys
import tempfile
import time
from collections.abc import Callable
from functools import partial
from pathlib import Path

import numpy as np

from filefinder.chunking import Chunk
from filefinder.embedder import LazyEmbedder
from filefinder.models import DEFAULT_MODEL
from filefinder.search import Mode, Searcher
from filefinder.store import FileRecord, Part, Store, open_store
from practice import DOCUMENTS, QUESTIONS

FILES = 5_000
PASSAGES_PER_FILE = 10
DIMENSIONS = 384


def big_store(folder: Path) -> Store:
    """A large index with real sentences, but random meanings to save time."""
    rng = random.Random(1)  # noqa: S311
    numbers = np.random.default_rng(1)
    sentences = [page for pages in DOCUMENTS.values() for page in pages]
    store = Store(folder / "index.db")
    folder_id = store.add_folder(Path("/speed"))
    store.use_model(DEFAULT_MODEL.id)
    for number in range(FILES):
        chunks = [
            Chunk(page, " ".join(rng.sample(sentences, 3)))
            for page in range(1, PASSAGES_PER_FILE + 1)
        ]
        name = f"document {number}.pdf"
        store.save_file(folder_id, FileRecord(f"/speed/{name}", 1, 1, name, "ok"), chunks)
    last = 0
    while rows := store.chunks_without_vectors(last, 5_000):
        vectors = numbers.normal(size=(len(rows), DIMENSIONS)).astype(np.float32)
        vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
        store.save_vectors([Part(chunk_id, 0, 200) for chunk_id, _ in rows], vectors)
        last = rows[-1][0]
    return store


def timed(action: Callable[[], object]) -> float:
    start = time.perf_counter()
    action()
    return (time.perf_counter() - start) * 1000


def memory_mb() -> float | None:
    if sys.platform != "win32":
        import resource

        used = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return used / (1024 * 1024 if sys.platform == "darwin" else 1024)
    import ctypes

    class Counters(ctypes.Structure):
        _fields_ = [
            ("size", ctypes.c_ulong),
            ("faults", ctypes.c_ulong),
            *[(f"value{number}", ctypes.c_size_t) for number in range(8)],
        ]

    counters = Counters()
    counters.size = ctypes.sizeof(counters)
    process = ctypes.windll.kernel32.GetCurrentProcess
    process.restype = ctypes.c_void_p
    query = ctypes.windll.kernel32.K32GetProcessMemoryInfo
    query.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
    if not query(process(), ctypes.byref(counters), counters.size):
        return None
    return float(counters.value0) / 1_000_000  # the largest amount so far


def main() -> None:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        start = time.perf_counter()
        store = big_store(Path(folder))
        built = time.perf_counter() - start
        size = store.path.stat().st_size / 1_000_000
        print(f"{FILES:,} files, {FILES * PASSAGES_PER_FILE:,} passages, index {size:.0f} MB")
        print(f"(built in {built:.0f} s with random meanings)")
        print(f"Opening and checking the index: {timed(lambda: open_store(store.path)):.0f} ms")
        searcher = Searcher(store, LazyEmbedder(DEFAULT_MODEL))
        first = timed(lambda: searcher.search("first question"))
        print(f"First search, which also loads the model: {first:.0f} ms")
        for mode in Mode:
            times = [timed(partial(searcher.search, question.text, mode)) for question in QUESTIONS]
            slow = sorted(times)[int(len(times) * 0.95)]
            print(f"{mode:9} typical {statistics.median(times):4.0f} ms, slow {slow:4.0f} ms")
        print(f"Most memory used: {memory_mb():.0f} MB")


if __name__ == "__main__":
    main()
