"""Finds documents in the chosen folders and keeps the index up to date.

Files are only ever opened for reading, and only inside a chosen folder.
"""

import hashlib
import os
import stat
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from filefinder.chunking import chunk_pages
from filefinder.reader_process import DirectReader, Reader, ReadingStopped
from filefinder.readers import (
    MAX_FILE_BYTES,
    SUPPORTED_EXTENSIONS,
    UnreadableDocument,
)
from filefinder.store import FileRecord, Folder, Store

# Windows marks files that OneDrive would have to download with these flags.
_WINDOWS_ONLINE_ONLY = 0x1000 | 0x40000 | 0x400000
# macOS does the same for iCloud files.
_MAC_ONLINE_ONLY = 0x40000000

# Files with these results are tried again on every scan.
_TRY_AGAIN = frozenset({"unreadable", "online_only"})


class FolderRefused(Exception):
    """This folder cannot be added. The message is for people."""


@dataclass
class Listing:
    files: list[Path] = field(default_factory=list)
    unreadable_folders: list[Path] = field(default_factory=list)


def check_new_folder(raw: str, existing: list[Path], data_dir: Path) -> Path:
    """Decide whether a folder may be added, and return its real location."""
    raw = raw.strip()
    # Checked before touching the path, because even looking would use the network.
    if raw.startswith(("\\\\", "//")):
        raise FolderRefused("Network folders are not supported. Choose a folder on this computer.")
    if not raw or "\x00" in raw or not Path(raw).is_absolute():
        raise FolderRefused("Enter the full path of a folder.")
    try:
        path = Path(raw).resolve(strict=True)
    except (OSError, RuntimeError) as error:
        raise FolderRefused("That folder was not found.") from error
    if str(path).startswith("\\\\"):
        raise FolderRefused("Network folders are not supported. Choose a folder on this computer.")
    if not path.is_dir():
        raise FolderRefused("That is a file. Choose a folder.")
    if path.is_relative_to(data_dir):
        raise FolderRefused("That folder holds FileFinder's own data.")
    for other in existing:
        # The same folder can be typed with different capital letters.
        if path == other or (other.exists() and path.samefile(other)):
            raise FolderRefused("That folder has already been added.")
        if path.is_relative_to(other):
            raise FolderRefused(f"That folder is already included in {other}.")
        if other.is_relative_to(path):
            raise FolderRefused(f"Remove {other} first, because this folder contains it.")
    return path


def list_documents(root: Path, data_dir: Path) -> Listing:
    """List supported files. Links are skipped, as they can lead outside the folder."""
    listing = Listing()
    waiting = [root]
    while waiting:
        folder = waiting.pop()
        try:
            with os.scandir(folder) as entries:
                for entry in entries:
                    # Hidden files, and the lock files Word makes while editing.
                    if entry.name.startswith((".", "~$")):
                        continue
                    if entry.is_symlink() or entry.is_junction():
                        continue
                    path = Path(entry.path)
                    if entry.is_dir(follow_symlinks=False):
                        if path != data_dir:
                            waiting.append(path)
                    elif (
                        entry.is_file(follow_symlinks=False)
                        and path.suffix.lower() in SUPPORTED_EXTENSIONS
                    ):
                        listing.files.append(path)
        except OSError:
            listing.unreadable_folders.append(folder)
    listing.files.sort()
    return listing


def is_online_only(info: os.stat_result) -> bool:
    """True if opening the file would make the computer download it."""
    if sys.platform == "win32":
        return bool(info.st_file_attributes & _WINDOWS_ONLINE_ONLY)
    if sys.platform == "darwin":
        return bool(info.st_flags & _MAC_ONLINE_ONLY)
    return False


def ensure_inside(root: Path, path: Path) -> None:
    """Refuse links and anything that is not really inside `root`."""
    if path.resolve(strict=True) != path or not path.is_relative_to(root):
        raise PermissionError("This file is outside the chosen folder.")


def read_inside(root: Path, path: Path) -> bytes:
    """Read a file, but only if it is an ordinary file really inside `root`."""
    ensure_inside(root, path)
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    with os.fdopen(os.open(path, flags), "rb") as file:
        info = os.fstat(file.fileno())
        if not stat.S_ISREG(info.st_mode):
            raise PermissionError("This is not an ordinary file.")
        # One extra byte shows whether the file is over the limit. Asking only for
        # what is needed matters: Python reserves the full amount for every file.
        return file.read(min(info.st_size, MAX_FILE_BYTES) + 1)


def scan_folder(
    store: Store,
    folder: Folder,
    data_dir: Path,
    *,
    reader: Reader | None = None,
    should_stop: Callable[[], bool] = lambda: False,
    on_progress: Callable[[int, int], None] = lambda done, total: None,
) -> None:
    """Bring the index up to date with one folder."""
    reader = reader or DirectReader()
    root = folder.path
    listing = list_documents(root, data_dir)
    if root in listing.unreadable_folders:
        # Perhaps an unplugged drive. Keep what we know instead of deleting it.
        store.set_folder_problem(folder.id, "This folder cannot be opened right now.")
        return
    if folder.problem:
        store.set_folder_problem(folder.id, "")

    known = store.files(folder.id)
    found = {str(path) for path in listing.files}
    gone = [
        record
        for path, record in known.items()
        if path not in found
        and not any(Path(path).is_relative_to(bad) for bad in listing.unreadable_folders)
    ]
    renames = _Renames(gone, [path for path in listing.files if str(path) not in known])
    store.remove_files(record.path for record in gone if record not in renames)

    total = len(listing.files)
    on_progress(0, total)
    for done, path in enumerate(listing.files, start=1):
        if should_stop() or not _update_file(
            store, folder, path, known.get(str(path)), renames, reader
        ):
            return
        on_progress(done, total)
    store.remove_files(renames.not_found())


class _Renames:
    """Recognises files that only moved, so their text is not worked out again."""

    def __init__(self, gone: list[FileRecord], new: list[Path]) -> None:
        # A rename keeps the size, so other missing files can be forgotten at once.
        sizes = set()
        for path in new:
            try:
                sizes.add((path.suffix.lower(), path.lstat().st_size))
            except OSError:
                continue
        self._possible: dict[tuple[str, str], list[FileRecord]] = {}
        for record in gone:
            extension = Path(record.path).suffix.lower()
            if record.sha256 and (extension, record.size) in sizes:
                self._possible.setdefault((extension, record.sha256), []).append(record)

    def __contains__(self, record: FileRecord) -> bool:
        return any(record in records for records in self._possible.values())

    def take(self, path: Path, digest: str) -> FileRecord | None:
        """The missing file with this exact content. Each is used only once."""
        records = self._possible.get((path.suffix.lower(), digest))
        return records.pop(0) if records else None

    def not_found(self) -> list[str]:
        return [record.path for records in self._possible.values() for record in records]


def _update_file(
    store: Store,
    folder: Folder,
    path: Path,
    old: FileRecord | None,
    renames: _Renames,
    reader: Reader,
) -> bool:
    """Index one file if needed. False means to stop scanning this folder."""
    size = modified_ns = 0
    digest = ""
    if old is not None and old.status == "scan" and reader.reads_scans:
        # It could not be read before, because reading scans was not set up.
        old = None

    def save(status: str, message: str) -> bool:
        record = FileRecord(str(path), size, modified_ns, digest, status, message)
        return store.save_file(folder.id, record, [])

    try:
        info = path.lstat()
        size, modified_ns = info.st_size, info.st_mtime_ns
        if (
            old is not None
            and old.status not in _TRY_AGAIN
            and (old.size, old.modified_ns) == (size, modified_ns)
        ):
            return True
        if is_online_only(info):
            return save("online_only", "Stored online only. Download it to make it searchable.")
        if size > MAX_FILE_BYTES:
            return save("too_large", "This file is too large to read.")
        data = read_inside(folder.path, path)
    except FileNotFoundError:
        # Deleted while we were scanning.
        store.remove_files([str(path)])
        return True
    except OSError:
        return save("unreadable", "This file cannot be opened. Another program may be using it.")

    digest = hashlib.sha256(data).hexdigest()
    if old is not None and old.sha256 == digest:
        store.touch_file(FileRecord(str(path), size, modified_ns, digest, old.status))
        return True
    if old is None and (previous := renames.take(path, digest)) is not None:
        moved = FileRecord(str(path), size, modified_ns, digest, previous.status)
        if store.rename_file(previous.path, moved):
            return True
    try:
        document = reader.read(path.suffix.lower(), data)
    except ReadingStopped:
        return False
    except UnreadableDocument as error:
        return save(error.status, str(error))
    record = FileRecord(str(path), size, modified_ns, digest, document.status, document.message)
    return store.save_file(folder.id, record, chunk_pages(document.pages))
