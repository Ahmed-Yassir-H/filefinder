"""Runs scans in the background, so the window never freezes."""

import logging
import queue
import threading
from dataclasses import dataclass
from pathlib import Path

from filefinder.scanner import scan_folder
from filefinder.store import Store

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Progress:
    scanning: bool
    done: int
    total: int


class Indexer:
    def __init__(self, store: Store, data_dir: Path) -> None:
        self._store = store
        self._data_dir = data_dir
        self._queue: queue.Queue[int | None] = queue.Queue()
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._waiting: set[int] = set()
        self._current: int | None = None
        self._done = 0
        self._total = 0
        self._thread = threading.Thread(target=self._run, name="indexer", daemon=True)

    def start(self) -> None:
        self._thread.start()
        for folder in self._store.folders():
            self.request(folder.id)

    def stop(self) -> None:
        self._stop.set()
        self._queue.put(None)
        self._thread.join(timeout=10)

    def request(self, folder_id: int) -> None:
        """Ask for a scan. Asking twice before it starts does it once."""
        with self._lock:
            if folder_id in self._waiting:
                return
            self._waiting.add(folder_id)
        self._queue.put(folder_id)

    def progress(self) -> Progress:
        with self._lock:
            busy = bool(self._waiting) or self._current is not None
            return Progress(busy, self._done, self._total)

    def _set_progress(self, done: int, total: int) -> None:
        with self._lock:
            self._done, self._total = done, total

    def _run(self) -> None:
        while (folder_id := self._queue.get()) is not None and not self._stop.is_set():
            with self._lock:
                self._waiting.discard(folder_id)
                self._current = folder_id
                self._done = self._total = 0
            try:
                self._scan(folder_id)
            except Exception:
                # One bad scan must not stop later ones. Details stay out of the
                # message, because they could contain private file names.
                log.warning("A folder scan stopped because of an unexpected error.")
                self._report_failure(folder_id)
            finally:
                with self._lock:
                    self._current = None

    def _scan(self, folder_id: int) -> None:
        folder = next((f for f in self._store.folders() if f.id == folder_id), None)
        if folder is not None:
            scan_folder(
                self._store,
                folder,
                self._data_dir,
                should_stop=self._stop.is_set,
                on_progress=self._set_progress,
            )

    def _report_failure(self, folder_id: int) -> None:
        try:
            self._store.set_folder_problem(folder_id, "Something went wrong. Try updating again.")
        except Exception:
            log.warning("The index could not be updated.")
