"""Notices when files change, so the index stays up to date by itself.

An event is only a hint that something happened. The scan that follows looks at
the real files, so a missed, repeated or confusing event cannot cause mistakes.
"""

import logging
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers.api import BaseObserver, ObservedWatch

from filefinder.readers import SUPPORTED_EXTENSIONS
from filefinder.store import Store

log = logging.getLogger(__name__)

# Wait for this much quiet, because saving one file causes several events.
QUIET_SECONDS = 1.0
# But do not wait forever if a folder is always busy.
LONGEST_WAIT_SECONDS = 10.0
# Reconnect to folders that disappeared and came back, such as a USB drive.
RECONNECT_SECONDS = 15.0
# A full check now and then catches anything the computer did not report.
FULL_CHECK_SECONDS = 15 * 60.0


class Watcher:
    def __init__(self, store: Store, data_dir: Path, request_scan: Callable[[int], None]) -> None:
        self._store = store
        self._data_dir = data_dir
        self._request_scan = request_scan
        self._observer = _new_observer()
        self._watches: dict[int, ObservedWatch] = {}
        self._changed: dict[int, tuple[float, float]] = {}  # first and latest event
        self._wake = threading.Condition()
        self._sync_lock = threading.Lock()
        self._stopping = False
        self._thread = threading.Thread(target=self._run, name="watcher", daemon=True)

    def start(self) -> None:
        self._observer.start()
        self.sync()
        self._thread.start()

    def stop(self) -> None:
        with self._wake:
            self._stopping = True
            self._wake.notify()
        self._thread.join(timeout=5)
        self._observer.stop()
        self._observer.join(timeout=5)

    def sync(self) -> list[int]:
        """Watch exactly the chosen folders. Returns the ones newly watched."""
        added = []
        with self._sync_lock:
            wanted = {folder.id: folder.path for folder in self._store.folders()}
            working = {emitter.watch for emitter in self._observer.emitters if emitter.is_alive()}
            for folder_id, watch in list(self._watches.items()):
                if folder_id not in wanted or watch not in working:
                    del self._watches[folder_id]
                    self._unwatch(watch)
            for folder_id, path in wanted.items():
                if folder_id not in self._watches and path.is_dir():
                    handler = _Handler(self._data_dir, folder_id, self._note_change)
                    try:
                        self._watches[folder_id] = self._observer.schedule(
                            handler, str(path), recursive=True
                        )
                        added.append(folder_id)
                    except OSError:
                        # The regular full check still covers this folder.
                        log.warning("A folder could not be watched for changes.")
        return added

    def _unwatch(self, watch: ObservedWatch) -> None:
        try:
            self._observer.unschedule(watch)
        except (KeyError, OSError):
            log.debug("A folder was already no longer watched.")

    def _note_change(self, folder_id: int) -> None:
        now = time.monotonic()
        with self._wake:
            first, _ = self._changed.get(folder_id, (now, now))
            self._changed[folder_id] = (first, now)
            self._wake.notify()

    def _run(self) -> None:
        now = time.monotonic()
        next_reconnect = now + RECONNECT_SECONDS
        next_full_check = now + FULL_CHECK_SECONDS
        while True:
            with self._wake:
                self._wake.wait(self._seconds_until_ready(next_reconnect))
                if self._stopping:
                    return
                ready = self._take_ready()
            now = time.monotonic()
            try:
                if now >= next_reconnect:
                    next_reconnect = now + RECONNECT_SECONDS
                    # Things may have changed while a folder was away.
                    ready += self.sync()
                if now >= next_full_check:
                    next_full_check = now + FULL_CHECK_SECONDS
                    ready += [folder.id for folder in self._store.folders()]
            except Exception:
                log.warning("Watching for changes had a problem and will try again.")
            for folder_id in dict.fromkeys(ready):
                self._request_scan(folder_id)

    def _due(self, first: float, latest: float) -> float:
        return min(latest + QUIET_SECONDS, first + LONGEST_WAIT_SECONDS)

    def _seconds_until_ready(self, next_reconnect: float) -> float:
        times = [self._due(*change) for change in self._changed.values()]
        return max(0.0, min([next_reconnect, *times]) - time.monotonic())

    def _take_ready(self) -> list[int]:
        now = time.monotonic()
        ready = [
            folder_id for folder_id, change in self._changed.items() if self._due(*change) <= now
        ]
        for folder_id in ready:
            del self._changed[folder_id]
        return ready


class _Handler(FileSystemEventHandler):
    def __init__(self, data_dir: Path, folder_id: int, note_change: Callable[[int], None]) -> None:
        self._data_dir = data_dir
        self._folder_id = folder_id
        self._note_change = note_change

    def dispatch(self, event: FileSystemEvent) -> None:
        if matters(event, self._data_dir):
            self._note_change(self._folder_id)


def matters(event: FileSystemEvent, data_dir: Path) -> bool:
    """Could this event change what is searchable?"""
    if event.event_type == "events_lost":
        return True
    paths = [Path(str(path)) for path in (event.src_path, event.dest_path) if path]
    # The index may be inside a chosen folder. Reacting to it would never end.
    if all(path.is_relative_to(data_dir) for path in paths):
        return False
    if event.event_type in ("deleted", "moved"):
        # Windows does not say whether a deleted item was a file or a folder.
        return True
    if event.is_directory:
        return event.event_type == "created"
    # "opened" and "closed_no_write" are left out: they come from only reading.
    return event.event_type in ("created", "modified", "attrib", "closed") and any(
        path.suffix.lower() in SUPPORTED_EXTENSIONS for path in paths
    )


def _new_observer() -> BaseObserver:
    if sys.platform == "win32":
        from watchdog.observers.read_directory_changes import WindowsApiObserver
        from watchdog.observers.winapi import (
            FILE_NOTIFY_CHANGE_LAST_ACCESS,
            WATCHDOG_FILE_NOTIFY_FLAGS,
        )

        # Reading a file updates its "last opened" time. That is not a change.
        return WindowsApiObserver(
            notify_filter=WATCHDOG_FILE_NOTIFY_FLAGS & ~FILE_NOTIFY_CHANGE_LAST_ACCESS
        )
    from watchdog.observers import Observer

    return Observer()
