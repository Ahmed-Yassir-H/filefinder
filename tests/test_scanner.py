"""Scanning real (fake) folders: changes, problems and staying inside them."""

import hashlib
import os
import sys
from pathlib import Path

import numpy as np
import pytest

from filefinder import scanner
from filefinder.reader_process import DirectReader
from filefinder.scanner import (
    FolderRefused,
    check_new_folder,
    list_documents,
    read_inside,
    scan_folder,
)
from filefinder.search import Searcher
from filefinder.store import Part, Store
from make_samples import write_samples


def scan(store: Store, data_dir: Path) -> None:
    for folder in store.folders():
        scan_folder(store, folder, data_dir)


def names(store: Store, query: str) -> list[str]:
    return [hit.name for hit in Searcher(store, None).search(query).hits]


def link_folder(link: Path, target: Path) -> None:
    """A link that needs no special rights: a junction on Windows."""
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(target), str(link))
    else:
        link.symlink_to(target, target_is_directory=True)


@pytest.fixture
def folder(store: Store, docs: Path) -> Path:
    store.add_folder(docs)
    return docs


# The fake samples


def test_samples_are_searchable_and_never_changed(
    store: Store, folder: Path, data_dir: Path
) -> None:
    write_samples(folder)

    def fingerprint() -> dict[str, tuple[str, int]]:
        return {
            str(path): (hashlib.sha256(path.read_bytes()).hexdigest(), path.stat().st_mtime_ns)
            for path in folder.rglob("*")
            if path.is_file()
        }

    before = fingerprint()
    scan(store, data_dir)

    (hit,) = Searcher(store, None).search("HL-MOTOR-20391").hits
    assert (hit.name, hit.page) == ("1234.pdf", 2)
    assert names(store, "bayaran elektrik") == ["scan0007.docx"]
    assert names(store, "deposit") == ["untitled (3).docx"]
    assert names(store, "sourdough") == ["bread.md"]
    assert names(store, "gigi") == ["resit klinik 诊所 #1 (final) FINAL.txt"]
    assert {Path(p.path).name: p.status for p in store.problems()} == {
        "empty.txt": "empty",
        "broken.pdf": "broken",
        "locked.pdf": "protected",
        # Nothing here can read scans. See test_ocr.py for that.
        "shapes only.pdf": "scan",
        "scan_0110.pdf": "scan",
        "IMG_2041.jpg": "scan",
        "Screenshot 12.png": "scan",
    }
    store.remove_folder(store.folders()[0].id)
    assert fingerprint() == before


# Keeping up with changes


def test_add_change_rename_and_delete(store: Store, folder: Path, data_dir: Path) -> None:
    file = folder / "a.txt"
    file.write_text("apple", encoding="utf-8")
    scan(store, data_dir)
    assert names(store, "apple") == ["a.txt"]

    file.write_text("banana!", encoding="utf-8")
    scan(store, data_dir)
    assert names(store, "apple") == []
    assert names(store, "banana") == ["a.txt"]

    file = file.rename(folder / "b.txt")
    scan(store, data_dir)
    assert names(store, "banana") == ["b.txt"]

    file.unlink()
    scan(store, data_dir)
    assert names(store, "banana") == []
    assert store.folders()[0].file_count == 0


def test_renamed_file_keeps_its_text_without_reading_it_again(
    store: Store, folder: Path, data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (folder / "old.txt").write_text("apple", encoding="utf-8")
    (folder / "deleted.txt").write_text("other", encoding="utf-8")
    scan(store, data_dir)
    ((chunk_id, _), _) = sorted(store.chunks_without_vectors(0, 10), key=lambda row: row[1])
    store.save_vectors([Part(chunk_id, 0, 5)], np.ones((1, 4), dtype=np.float32))

    (folder / "sub").mkdir()
    (folder / "old.txt").rename(folder / "sub" / "fresh.txt")
    (folder / "deleted.txt").unlink()

    def fail(*_: object) -> None:
        raise AssertionError("worked out again")

    monkeypatch.setattr(DirectReader, "read", fail)
    scan(store, data_dir)
    assert names(store, "apple") == ["fresh.txt"]
    assert names(store, "fresh") == ["fresh.txt"]
    assert names(store, "old") == []
    assert store.count_without_vectors() == 0
    assert list(store.files(1)) == [str(folder / "sub" / "fresh.txt")]


def test_two_identical_files_renamed_together(store: Store, folder: Path, data_dir: Path) -> None:
    for name in ("one.txt", "two.txt"):
        (folder / name).write_text("twins", encoding="utf-8")
    scan(store, data_dir)
    (folder / "one.txt").rename(folder / "three.txt")
    (folder / "two.txt").rename(folder / "four.txt")
    scan(store, data_dir)
    assert sorted(names(store, "twins")) == ["four.txt", "three.txt"]


def test_same_size_but_different_content_is_not_a_rename(
    store: Store, folder: Path, data_dir: Path
) -> None:
    (folder / "a.txt").write_text("apple", encoding="utf-8")
    scan(store, data_dir)
    (folder / "a.txt").unlink()
    (folder / "b.txt").write_text("grape", encoding="utf-8")
    scan(store, data_dir)
    assert names(store, "apple") == []
    assert names(store, "grape") == ["b.txt"]


def test_unchanged_files_are_not_read_again(
    store: Store, folder: Path, data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (folder / "a.txt").write_text("apple", encoding="utf-8")
    scan(store, data_dir)

    def fail(*_: object) -> bytes:
        raise AssertionError("read again")

    monkeypatch.setattr(scanner, "read_inside", fail)
    scan(store, data_dir)
    assert names(store, "apple") == ["a.txt"]


def test_new_date_with_same_content_keeps_the_text(
    store: Store, folder: Path, data_dir: Path
) -> None:
    file = folder / "a.txt"
    file.write_text("apple", encoding="utf-8")
    scan(store, data_dir)
    os.utime(file, ns=(1_000_000_000, 1_000_000_000))
    scan(store, data_dir)
    assert names(store, "apple") == ["a.txt"]
    assert store.files(1)[str(file)].modified_ns == 1_000_000_000


def test_identical_files_are_both_found(store: Store, folder: Path, data_dir: Path) -> None:
    for name in ("one.txt", "two.txt"):
        (folder / name).write_text("twins", encoding="utf-8")
    scan(store, data_dir)
    assert sorted(names(store, "twins")) == ["one.txt", "two.txt"]


def test_missing_folder_keeps_its_index(store: Store, folder: Path, data_dir: Path) -> None:
    (folder / "a.txt").write_text("apple", encoding="utf-8")
    scan(store, data_dir)
    moved = folder.rename(folder.with_name("unplugged"))
    scan(store, data_dir)
    assert names(store, "apple") == ["a.txt"]
    assert store.folders()[0].problem

    moved.rename(folder)
    scan(store, data_dir)
    assert not store.folders()[0].problem


def test_subfolder_that_cannot_be_opened_keeps_its_index(
    store: Store, folder: Path, data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (folder / "sub").mkdir()
    (folder / "sub" / "a.txt").write_text("apple", encoding="utf-8")
    scan(store, data_dir)
    real_scandir = os.scandir

    def scandir(path: Path) -> object:
        if Path(path).name == "sub":
            raise PermissionError
        return real_scandir(path)

    monkeypatch.setattr(os, "scandir", scandir)
    scan(store, data_dir)
    assert names(store, "apple") == ["a.txt"]


def test_locked_file_is_reported_then_tried_again(
    store: Store, folder: Path, data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (folder / "a.txt").write_text("apple", encoding="utf-8")
    with monkeypatch.context() as patch:

        def locked(*_: object) -> bytes:
            raise PermissionError

        patch.setattr(scanner, "read_inside", locked)
        scan(store, data_dir)
    assert store.problems()[0].status == "unreadable"
    scan(store, data_dir)
    assert store.problems() == []
    assert names(store, "apple") == ["a.txt"]


def test_online_only_files_are_never_opened(
    store: Store, folder: Path, data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (folder / "cloud.txt").write_text("apple", encoding="utf-8")

    def fail(*_: object) -> bytes:
        raise AssertionError("an online-only file was opened")

    with monkeypatch.context() as patch:
        patch.setattr(scanner, "is_online_only", lambda _: True)
        patch.setattr(scanner, "read_inside", fail)
        scan(store, data_dir)
    assert store.problems()[0].status == "online_only"
    scan(store, data_dir)
    assert names(store, "apple") == ["cloud.txt"]


def test_large_file_is_reported_without_being_read(
    store: Store, folder: Path, data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(scanner, "MAX_FILE_BYTES", 10)
    (folder / "big.txt").write_text("x" * 11, encoding="utf-8")
    scan(store, data_dir)
    assert store.problems()[0].status == "too_large"


def test_removing_the_folder_stops_its_scan(store: Store, folder: Path, data_dir: Path) -> None:
    for number in range(5):
        (folder / f"{number}.txt").write_text("apple", encoding="utf-8")
    seen: list[int] = []

    def progress(done: int, _: int) -> None:
        seen.append(done)
        if done == 2:
            store.remove_folder(1)

    scan_folder(store, store.folders()[0], data_dir, on_progress=progress)
    assert seen == [0, 1, 2]
    assert names(store, "apple") == []


# Staying inside the chosen folder


def test_linked_folders_are_not_followed(
    store: Store, folder: Path, data_dir: Path, tmp_path: Path
) -> None:
    outside = tmp_path.resolve() / "outside"
    outside.mkdir()
    (outside / "private.txt").write_text("private", encoding="utf-8")
    link_folder(folder / "link", outside)
    scan(store, data_dir)
    assert names(store, "private") == []
    with pytest.raises(PermissionError):
        read_inside(folder, folder / "link" / "private.txt")


@pytest.mark.skipif(sys.platform == "win32", reason="Windows needs admin rights to link files")
def test_linked_files_are_not_followed(store: Store, folder: Path, data_dir: Path) -> None:
    secret = folder.parent / "private.txt"
    secret.write_text("private", encoding="utf-8")
    (folder / "link.txt").symlink_to(secret)
    scan(store, data_dir)
    assert names(store, "private") == []
    with pytest.raises(PermissionError):
        read_inside(folder, folder / "link.txt")


def test_reading_outside_the_folder_is_refused(docs: Path) -> None:
    secret = docs.parent / "private.txt"
    secret.write_text("private", encoding="utf-8")
    for path in (secret, docs / ".." / "private.txt"):
        with pytest.raises(PermissionError):
            read_inside(docs, path)


def test_skips_hidden_temporary_and_unsupported_files(docs: Path, data_dir: Path) -> None:
    for name in ("yes.TXT", ".hidden.txt", "~$lock.docx", "program.exe", "noextension"):
        (docs / name).write_text("x", encoding="utf-8")
    assert [path.name for path in list_documents(docs, data_dir).files] == ["yes.TXT"]


# Choosing folders


def test_accepts_a_normal_folder(docs: Path, data_dir: Path) -> None:
    assert check_new_folder(f" {docs} ", [], data_dir) == docs


@pytest.mark.parametrize(
    ("raw", "reason"),
    [
        ("", "full path"),
        ("docs", "full path"),
        ("../docs", "full path"),
        ("\\\\server\\share", "Network"),
        ("//server/share", "Network"),
    ],
)
def test_refuses_unsuitable_paths(raw: str, reason: str, data_dir: Path) -> None:
    with pytest.raises(FolderRefused, match=reason):
        check_new_folder(raw, [], data_dir)


def test_refuses_missing_files_and_own_data(docs: Path, data_dir: Path) -> None:
    file = docs / "a.txt"
    file.touch()
    data_dir.mkdir()
    for path, reason in ((docs / "no", "not found"), (file, "is a file"), (data_dir, "own data")):
        with pytest.raises(FolderRefused, match=reason):
            check_new_folder(str(path), [], data_dir)


def test_refuses_overlapping_folders(docs: Path, data_dir: Path) -> None:
    inner = docs / "inner"
    inner.mkdir()
    with pytest.raises(FolderRefused, match="already been added"):
        check_new_folder(str(docs), [docs], data_dir)
    with pytest.raises(FolderRefused, match="already included"):
        check_new_folder(str(inner), [docs], data_dir)
    with pytest.raises(FolderRefused, match="first"):
        check_new_folder(str(docs), [inner], data_dir)
