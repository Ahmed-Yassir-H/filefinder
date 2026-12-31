"""Runs scans in the background, so the window never freezes.

Files are read first, so exact words can be found quickly. Working out meanings
is slower and happens afterwards.
"""

import logging
import queue
import threading
from dataclasses import dataclass, replace
from enum import StrEnum
from pathlib import Path

from filefinder.chunking import split_parts
from filefinder.embedder import Embedder
from filefinder.reader_process import DirectReader, Reader
from filefinder.scanner import scan_folder
from filefinder.store import Part, Store

log = logging.getLogger(__name__)

CHUNKS_AT_ONCE = 8


class Stage(StrEnum):
    IDLE = "idle"
    READING = "reading"
    MEANINGS = "meanings"


class Meaning(StrEnum):
    READY = "ready"
    NOT_INSTALLED = "not_installed"
    FAILED = "failed"


@dataclass(frozen=True)
class Progress:
    stage: Stage
    done: int
    total: int
    meaning: Meaning
    paused: bool = False


class Indexer:
    def __init__(
        self,
        store: Store,
        data_dir: Path,
        embedder: Embedder | None,
        reader: Reader | None = None,
    ) -> None:
        self._store = store
        self._data_dir = data_dir
        self._embedder = embedder
        self._reader = reader or DirectReader()
        self._queue: queue.Queue[int | None] = queue.Queue()
        self._stop = threading.Event()
        self._running = threading.Event()  # cleared while paused
        self._running.set()
        self._lock = threading.Lock()
        self._waiting: set[int] = set()
        self._progress = Progress(
            Stage.IDLE, 0, 0, Meaning.READY if embedder else Meaning.NOT_INSTALLED
        )
        self._thread = threading.Thread(target=self._run, name="indexer", daemon=True)

    def start(self) -> None:
        if self._embedder is not None:
            self._store.use_model(self._embedder.id)
        self._thread.start()
        threading.Thread(target=self._warm_up, name="warm-up", daemon=True).start()
        for folder in self._store.folders():
            self.request(folder.id)

    def stop(self) -> None:
        self._stop.set()
        self._running.set()
        self._queue.put(None)
        self._reader.stop()
        self._thread.join(timeout=10)

    def _warm_up(self) -> None:
        """Load the model early, so the first search does not have to wait for it."""
        if self._embedder is not None:
            try:
                self._embedder.embed_query("warm up")
            except Exception:
                log.warning("The model could not be loaded. Exact words still work.")
                with self._lock:
                    self._progress = replace(self._progress, meaning=Meaning.FAILED)

    def pause(self) -> None:
        """Finish the current file, then wait. Nothing already indexed is lost."""
        with self._lock:
            if not self._stop.is_set():
                self._running.clear()
                self._progress = replace(self._progress, paused=True)

    def resume(self) -> None:
        with self._lock:
            self._running.set()
            self._progress = replace(self._progress, paused=False)

    def _closing(self) -> bool:
        """Wait here while paused. True when the app is closing."""
        self._running.wait()
        return self._stop.is_set()

    def request(self, folder_id: int) -> None:
        """Ask for a scan. Asking twice before it starts does it once."""
        with self._lock:
            if folder_id in self._waiting:
                return
            self._waiting.add(folder_id)
            if self._progress.stage is Stage.IDLE:
                self._set_locked(Stage.READING, 0, 0)
        self._queue.put(folder_id)

    def progress(self) -> Progress:
        with self._lock:
            return self._progress

    def _set_locked(
        self, stage: Stage, done: int, total: int, meaning: Meaning | None = None
    ) -> None:
        self._progress = replace(
            self._progress,
            stage=stage,
            done=done,
            total=total,
            meaning=meaning or self._progress.meaning,
        )

    def _set(self, stage: Stage, done: int, total: int, meaning: Meaning | None = None) -> None:
        with self._lock:
            self._set_locked(stage, done, total, meaning)

    def _run(self) -> None:
        while (folder_id := self._queue.get()) is not None and not self._closing():
            with self._lock:
                self._waiting.discard(folder_id)
                self._set_locked(Stage.READING, 0, 0)
            try:
                self._scan(folder_id)
            except Exception:
                # One bad scan must not stop later ones. Details stay out of the
                # message, because they could contain private file names.
                log.warning("A folder scan stopped because of an unexpected error.")
                self._report_failure(folder_id)
            if self._embedder is not None and not self._interrupted():
                try:
                    self._learn(self._embedder)
                except Exception:
                    log.warning("Meanings could not be worked out. Exact words still work.")
                    self._set(Stage.MEANINGS, 0, 0, Meaning.FAILED)
            with self._lock:
                if not self._waiting:
                    self._set_locked(Stage.IDLE, 0, 0)

    def _interrupted(self) -> bool:
        """New files should be readable before old ones get their meanings."""
        with self._lock:
            return self._stop.is_set() or bool(self._waiting)

    def _scan(self, folder_id: int) -> None:
        folder = next((f for f in self._store.folders() if f.id == folder_id), None)
        if folder is not None:
            scan_folder(
                self._store,
                folder,
                self._data_dir,
                reader=self._reader,
                should_stop=self._closing,
                on_progress=lambda done, total: self._set(Stage.READING, done, total),
            )

    def _learn(self, embedder: Embedder) -> None:
        total = self._store.count_without_vectors()
        done = 0
        last_id = 0
        while not self._closing() and not self._interrupted():
            chunks = self._store.chunks_without_vectors(last_id, CHUNKS_AT_ONCE)
            if not chunks:
                break
            self._set(Stage.MEANINGS, done, max(total, done))
            parts = [
                (Part(chunk_id, start, stop), text[start:stop])
                for chunk_id, text in chunks
                for start, stop in split_parts(text)
            ]
            vectors = embedder.embed_passages([text for _, text in parts])
            self._store.save_vectors([part for part, _ in parts], vectors)
            last_id = chunks[-1][0]
            done += len(chunks)
        self._set(self.progress().stage, 0, 0, Meaning.READY)

    def _report_failure(self, folder_id: int) -> None:
        try:
            self._store.set_folder_problem(folder_id, "Something went wrong. Try updating again.")
        except Exception:
            log.warning("The index could not be updated.")
