"""A file that crashes or freezes the reader must never take the app with it."""

import os
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from filefinder.reader_process import DirectReader, IsolatedReader, Line, ReadingStopped
from filefinder.readers import UnreadableDocument
from filefinder.scanner import scan_folder
from filefinder.search import Searcher
from filefinder.store import Store
from make_samples import pdf, samples, word


def dangerous_worker(line: Line, reads_scans: bool) -> None:
    """Stands in for a library with a serious bug. The file says what goes wrong."""
    while True:
        line.recv_bytes()
        data = line.recv_bytes()
        if data == b"crash":
            os._exit(3)
        if data == b"freeze":
            time.sleep(60)
        if data == b"nonsense":
            line.send_bytes(b"\x80\x04not json")
            continue
        line.send_bytes(b'{"status": "ok", "message": "", "pages": [[null, "fine"]]}')


@pytest.fixture(scope="module")
def isolated() -> Iterator[IsolatedReader]:
    reader = IsolatedReader(reads_scans=False)
    yield reader
    reader.stop()


@pytest.fixture
def dangerous() -> Iterator[IsolatedReader]:
    reader = IsolatedReader(reads_scans=False, worker=dangerous_worker, give_up_seconds=3)
    yield reader
    reader.stop()


@pytest.mark.parametrize(
    ("extension", "data"),
    [
        (".pdf", pdf(["First"], ["Second"])),
        (".docx", word(["Bil Elektrik"], [["Jumlah", "RM 1"]])),
        (".txt", "Café 诊所".encode()),
        (".md", b""),
        (".pdf", samples()["scan_0110.pdf"]),
    ],
)
def test_same_result_as_reading_directly(
    isolated: IsolatedReader, extension: str, data: bytes
) -> None:
    assert isolated.read(extension, data) == DirectReader().read(extension, data)


@pytest.mark.parametrize("name", ["broken.pdf", "locked.pdf"])
def test_same_reasons_as_reading_directly(isolated: IsolatedReader, name: str) -> None:
    results = []
    for reader in (isolated, DirectReader()):
        with pytest.raises(UnreadableDocument) as caught:
            reader.read(".pdf", samples()[name])
        results.append((caught.value.status, str(caught.value)))
    assert results[0] == results[1]


def test_unexpected_error_in_the_helper_is_reported(isolated: IsolatedReader) -> None:
    with pytest.raises(UnreadableDocument, match="could not be read"):
        isolated.read(".unknown", b"data")
    assert isolated.read(".txt", b"still works").pages[0].text == "still works"


@pytest.mark.parametrize(
    ("data", "reason"),
    [(b"crash", "made the reader stop"), (b"freeze", "too long"), (b"nonsense", "reader stop")],
)
def test_the_next_file_is_read_after_a_disaster(
    dangerous: IsolatedReader, data: bytes, reason: str
) -> None:
    with pytest.raises(UnreadableDocument, match=reason):
        dangerous.read(".pdf", data)
    assert dangerous.read(".pdf", b"normal").pages[0].text == "fine"


def test_scan_continues_past_a_file_that_crashes_the_reader(
    store: Store, docs: Path, data_dir: Path, dangerous: IsolatedReader
) -> None:
    for name, content in (("a.txt", b"normal"), ("b.pdf", b"crash"), ("c.txt", b"normal")):
        (docs / name).write_bytes(content)
    store.add_folder(docs)
    scan_folder(store, store.folders()[0], data_dir, reader=dangerous)
    names = [hit.name for hit in Searcher(store, None).search("fine").hits]
    assert sorted(names) == ["a.txt", "c.txt"]
    (problem,) = store.problems()
    assert Path(problem.path).name == "b.pdf"
    assert "skipped" in problem.message


def test_closing_interrupts_reading_and_blames_no_file(
    store: Store, docs: Path, data_dir: Path
) -> None:
    (docs / "slow.pdf").write_bytes(b"freeze")
    store.add_folder(docs)
    reader = IsolatedReader(reads_scans=False, worker=dangerous_worker)
    threading.Timer(2, reader.stop).start()
    start = time.monotonic()
    scan_folder(store, store.folders()[0], data_dir, reader=reader)
    assert time.monotonic() - start < 20
    # Nothing is saved, so the file is simply read next time.
    assert store.problems() == []
    assert store.folders()[0].file_count == 0
    with pytest.raises(ReadingStopped):
        reader.read(".txt", b"x")


def test_helper_that_dies_while_starting_is_noticed(monkeypatch: pytest.MonkeyPatch) -> None:
    """Windows gives no sign of this on the connection itself."""
    reader = IsolatedReader(reads_scans=False, worker=dangerous_worker, give_up_seconds=30)
    start_helper = reader._helper

    def die_at_birth() -> Line:
        line = start_helper()
        assert reader._process is not None
        reader._process.kill()
        return line

    monkeypatch.setattr(reader, "_helper", die_at_birth)
    start = time.monotonic()
    with pytest.raises(UnreadableDocument, match="reader stop"):
        reader.read(".txt", b"normal")
    assert time.monotonic() - start < 10
    monkeypatch.undo()
    assert reader.read(".txt", b"normal").pages[0].text == "fine"
    reader.stop()


def test_closing_while_the_helper_is_starting(monkeypatch: pytest.MonkeyPatch) -> None:
    reader = IsolatedReader(reads_scans=False, worker=dangerous_worker, give_up_seconds=30)
    start_helper = reader._helper

    def close_at_birth() -> Line:
        line = start_helper()
        reader.stop()
        return line

    monkeypatch.setattr(reader, "_helper", close_at_birth)
    start = time.monotonic()
    with pytest.raises(ReadingStopped):
        reader.read(".txt", b"normal")
    assert time.monotonic() - start < 10
