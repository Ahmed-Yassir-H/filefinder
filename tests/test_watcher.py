"""Noticing changes, pausing, and opening files safely."""

import shutil
import subprocess
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from watchdog.events import (
    DirCreatedEvent,
    DirModifiedEvent,
    EventsLostEvent,
    FileClosedNoWriteEvent,
    FileCreatedEvent,
    FileDeletedEvent,
    FileModifiedEvent,
    FileMovedEvent,
    FileOpenedEvent,
    FileSystemEvent,
)

from conftest import FakeEmbedder
from filefinder import watcher as watcher_module
from filefinder.indexer import Indexer, Stage
from filefinder.opener import CannotOpen, open_document
from filefinder.scanner import scan_folder
from filefinder.search import Searcher
from filefinder.store import Store
from filefinder.watcher import Watcher, matters


def wait_for(condition: Callable[[], bool], seconds: float = 20) -> None:
    deadline = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < deadline, "it took too long"
        time.sleep(0.02)


@pytest.mark.parametrize(
    ("event", "expected"),
    [
        (FileCreatedEvent("/docs/a.PDF"), True),
        (FileModifiedEvent("/docs/a.txt"), True),
        (FileModifiedEvent("/docs/program.exe"), False),
        (FileDeletedEvent("/docs/maybe a folder"), True),
        (FileMovedEvent("/docs/a.tmp", "/docs/a.docx"), True),
        (DirCreatedEvent("/docs/new"), True),
        (DirModifiedEvent("/docs"), False),
        (EventsLostEvent("/docs"), True),
        # Only reading a file must never start a scan, or scans would never end.
        (FileOpenedEvent("/docs/a.txt"), False),
        (FileClosedNoWriteEvent("/docs/a.txt"), False),
        # Neither must saving our own index.
        (FileModifiedEvent("/data/index.txt"), False),
        (FileDeletedEvent("/data/index.db-wal"), False),
    ],
)
def test_which_events_matter(event: FileSystemEvent, expected: bool) -> None:
    assert matters(event, Path("/data")) is expected


@pytest.fixture
def requests() -> list[int]:
    return []


@pytest.fixture
def watcher(
    store: Store, data_dir: Path, requests: list[int], monkeypatch: pytest.MonkeyPatch
) -> Iterator[Watcher]:
    monkeypatch.setattr(watcher_module, "QUIET_SECONDS", 0.3)
    monkeypatch.setattr(watcher_module, "RECONNECT_SECONDS", 0.5)
    running = Watcher(store, data_dir, requests.append)
    running.start()
    yield running
    running.stop()


def test_many_quick_changes_cause_one_scan(
    store: Store, docs: Path, watcher: Watcher, requests: list[int]
) -> None:
    folder_id = store.add_folder(docs)
    watcher.sync()
    for number in range(20):
        (docs / f"{number}.txt").write_text("x", encoding="utf-8")
    wait_for(lambda: bool(requests))
    time.sleep(1)
    assert requests == [folder_id]


def test_scanning_does_not_cause_another_scan(
    store: Store, docs: Path, data_dir: Path, watcher: Watcher, requests: list[int]
) -> None:
    (docs / "a.txt").write_text("apple", encoding="utf-8")
    store.add_folder(docs)
    watcher.sync()
    time.sleep(0.8)  # let events from creating the file pass
    requests.clear()
    scan_folder(store, store.folders()[0], data_dir)
    assert store.folders()[0].file_count == 1
    time.sleep(1)
    assert requests == []


def test_index_inside_a_chosen_folder_does_not_cause_endless_scans(
    docs: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(watcher_module, "QUIET_SECONDS", 0.2)
    data = docs / "app data"
    inner = Store(data / "index.db")
    inner.add_folder(docs)
    requests: list[int] = []
    running = Watcher(inner, data, requests.append)
    running.start()
    try:
        (docs / "a.txt").write_text("apple", encoding="utf-8")
        wait_for(lambda: bool(requests))
        time.sleep(0.5)
        requests.clear()
        scan_folder(inner, inner.folders()[0], data)
        time.sleep(0.8)
        assert requests == []
    finally:
        running.stop()


def test_removed_folder_is_no_longer_watched(
    store: Store, docs: Path, watcher: Watcher, requests: list[int]
) -> None:
    folder_id = store.add_folder(docs)
    watcher.sync()
    store.remove_folder(folder_id)
    watcher.sync()
    (docs / "a.txt").write_text("apple", encoding="utf-8")
    time.sleep(1)
    assert requests == []


def test_folder_that_comes_back_is_watched_again(
    store: Store, docs: Path, watcher: Watcher, requests: list[int]
) -> None:
    folder_id = store.add_folder(docs)
    watcher.sync()
    shutil.rmtree(docs)
    wait_for(lambda: not docs.exists())
    time.sleep(1.2)
    docs.mkdir()
    requests.clear()
    wait_for(lambda: folder_id in requests)
    requests.clear()
    time.sleep(0.5)
    (docs / "a.txt").write_text("apple", encoding="utf-8")
    wait_for(lambda: folder_id in requests)


def test_watching_does_not_stop_the_user_renaming_files_and_folders(
    store: Store, docs: Path, watcher: Watcher
) -> None:
    (docs / "sub").mkdir()
    (docs / "sub" / "a.txt").write_text("apple", encoding="utf-8")
    store.add_folder(docs)
    watcher.sync()
    (docs / "sub").rename(docs / "renamed")
    docs.rename(docs.with_name("moved"))
    assert (docs.with_name("moved") / "renamed" / "a.txt").is_file()


# Pausing


def test_pause_and_resume(store: Store, docs: Path, data_dir: Path, embedder: FakeEmbedder) -> None:
    for number in range(5):
        (docs / f"{number}.txt").write_text("motor", encoding="utf-8")
    store.add_folder(docs)
    indexer = Indexer(store, data_dir, embedder)
    indexer.pause()
    indexer.start()
    try:
        time.sleep(0.3)
        assert indexer.progress().paused
        assert store.folders()[0].file_count == 0
        indexer.resume()
        wait_for(lambda: indexer.progress().stage is Stage.IDLE)
        assert not indexer.progress().paused
        assert store.folders()[0].file_count == 5
        assert len(Searcher(store, embedder).search("vehicle").hits) == 5
    finally:
        indexer.stop()


def test_pause_in_the_middle_keeps_finished_files(
    store: Store, docs: Path, data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for number in range(30):
        (docs / f"{number}.txt").write_text(f"apple {number}", encoding="utf-8")
    store.add_folder(docs)
    indexer = Indexer(store, data_dir, None)
    save, reached = store.save_file, threading.Event()

    def save_then_pause(*args: object) -> bool:
        result = save(*args)  # type: ignore[arg-type]
        if store.folders()[0].file_count == 3:
            indexer.pause()
            reached.set()
        return result

    monkeypatch.setattr(store, "save_file", save_then_pause)
    indexer.start()
    try:
        assert reached.wait(20)
        time.sleep(0.3)
        assert store.folders()[0].file_count == 3
        assert len(Searcher(store, None).search("apple").hits) == 3
        indexer.resume()
        wait_for(lambda: store.folders()[0].file_count == 30)
    finally:
        indexer.stop()


def test_closing_while_paused_is_quick(store: Store, docs: Path, data_dir: Path) -> None:
    store.add_folder(docs)
    indexer = Indexer(store, data_dir, None)
    indexer.pause()
    indexer.start()
    start = time.monotonic()
    indexer.stop()
    assert time.monotonic() - start < 5
    assert not indexer._thread.is_alive()


# Opening files


def test_opens_only_supported_files_inside_the_folder(docs: Path) -> None:
    opened: list[Path] = []
    good = docs / "letter.pdf"
    program = docs / "program.exe"
    outside = docs.parent / "outside.txt"
    for path in (good, program, outside):
        path.write_text("x", encoding="utf-8")
    open_document(docs, good, opened.append)
    for path, reason in (
        (program, "type of file"),
        (outside, "cannot be opened"),
        (docs / ".." / "outside.txt", "cannot be opened"),
        (docs / "gone.txt", "moved or deleted"),
    ):
        with pytest.raises(CannotOpen, match=reason):
            open_document(docs, path, opened.append)
    assert opened == [good]


def test_folder_named_like_a_document_is_not_opened(docs: Path) -> None:
    (docs / "folder.pdf").mkdir()
    with pytest.raises(CannotOpen):
        open_document(docs, docs / "folder.pdf", lambda _: pytest.fail("opened a folder"))


@pytest.mark.parametrize("error", [OSError(), subprocess.CalledProcessError(1, "open")])
def test_no_program_for_the_file_is_explained(docs: Path, error: Exception) -> None:
    (docs / "a.txt").write_text("x", encoding="utf-8")

    def fail(_: Path) -> None:
        raise error

    with pytest.raises(CannotOpen, match="No program"):
        open_document(docs, docs / "a.txt", fail)
