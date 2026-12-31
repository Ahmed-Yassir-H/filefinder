"""The search index: one SQLite file holding folders, files, text and meanings."""

import re
import sqlite3
import threading
import unicodedata
from collections.abc import Iterable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from filefinder.chunking import Chunk
from filefinder.embedder import Vectors

MAX_QUERY_WORDS = 32
SNIPPET_WORDS = 40

# These mark matching words in a snippet. Readers strip control characters from
# documents, so a document can never contain them itself.
_MATCH_START = "\x02"
_MATCH_END = "\x03"

# Each step upgrades an index by one version. Never edit a step after release.
_UPGRADES = (
    """
CREATE TABLE folders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    path TEXT NOT NULL UNIQUE,
    problem TEXT NOT NULL DEFAULT ''
);
CREATE TABLE files (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    folder_id INTEGER NOT NULL REFERENCES folders(id) ON DELETE CASCADE,
    path TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    size INTEGER NOT NULL,
    modified_ns INTEGER NOT NULL,
    sha256 TEXT NOT NULL,
    status TEXT NOT NULL,
    message TEXT NOT NULL
);
CREATE INDEX files_by_folder ON files(folder_id);
CREATE TABLE chunks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    file_id INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    page INTEGER,
    text TEXT NOT NULL
);
CREATE INDEX chunks_by_file ON chunks(file_id);
CREATE VIRTUAL TABLE chunks_fts USING fts5(
    text, name, content='chunks', content_rowid='id',
    tokenize='unicode61 remove_diacritics 2'
);
CREATE TRIGGER chunks_added AFTER INSERT ON chunks BEGIN
    INSERT INTO chunks_fts(rowid, text, name) VALUES (new.id, new.text, new.name);
END;
CREATE TRIGGER chunks_removed AFTER DELETE ON chunks BEGIN
    INSERT INTO chunks_fts(chunks_fts, rowid, text, name)
    VALUES ('delete', old.id, old.text, old.name);
END;
INSERT INTO chunks_fts(chunks_fts, rank) VALUES ('secure-delete', 1);
""",
    # Version 2 adds meanings. "state" remembers which model made them, and a
    # counter that changes with them, so a copy in memory knows when it is old.
    """
CREATE TABLE vectors (
    chunk_id INTEGER NOT NULL REFERENCES chunks(id) ON DELETE CASCADE,
    start INTEGER NOT NULL,
    stop INTEGER NOT NULL,
    vector BLOB NOT NULL,
    PRIMARY KEY (chunk_id, start)
);
CREATE TABLE state (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    model TEXT NOT NULL,
    vectors_changed INTEGER NOT NULL
);
INSERT INTO state VALUES (1, '', 0);
CREATE TRIGGER vectors_added AFTER INSERT ON vectors BEGIN
    UPDATE state SET vectors_changed = vectors_changed + 1;
END;
CREATE TRIGGER vectors_removed AFTER DELETE ON vectors BEGIN
    UPDATE state SET vectors_changed = vectors_changed + 1;
END;
""",
    # Version 3 adds settings, and renaming a file without reading it again.
    """
CREATE TABLE settings (
    name TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TRIGGER chunks_renamed AFTER UPDATE OF name ON chunks BEGIN
    INSERT INTO chunks_fts(chunks_fts, rowid, text, name)
    VALUES ('delete', old.id, old.text, old.name);
    INSERT INTO chunks_fts(rowid, text, name) VALUES (new.id, new.text, new.name);
END;
""",
)
SCHEMA_VERSION = len(_UPGRADES)


@dataclass(frozen=True)
class Folder:
    id: int
    path: Path
    problem: str
    file_count: int


@dataclass(frozen=True)
class FileRecord:
    """What the index knows about one file."""

    path: str
    size: int
    modified_ns: int
    sha256: str
    status: str
    message: str = ""


@dataclass(frozen=True)
class SnippetPart:
    text: str
    match: bool


@dataclass(frozen=True)
class Filters:
    """Limits a search to some files. The defaults allow every file."""

    extensions: frozenset[str] = frozenset()
    folder_id: int | None = None
    modified_from_ns: int | None = None
    modified_before_ns: int | None = None


@dataclass(frozen=True)
class Match:
    """The best passage of one file, for one way of searching."""

    file_id: int
    chunk_id: int
    score: float  # higher is better
    part: tuple[int, int] | None = None  # the closest part, for meaning matches


@dataclass(frozen=True)
class Passage:
    file_id: int
    name: str
    path: str
    page: int | None
    modified_ns: int
    snippet: list[SnippetPart]


@dataclass(frozen=True)
class Part:
    """A piece of a chunk with its own meaning vector."""

    chunk_id: int
    start: int
    stop: int


@dataclass(frozen=True)
class _VectorCopy:
    changed: int
    parts: list[tuple[int, int, int, int]]  # file, chunk, start, stop
    vectors: Vectors


def open_store(path: Path) -> tuple["Store", bool]:
    """Open the index. If the file is damaged, start again with an empty one.

    Nothing of the user's is lost: the index can be made again from their files.
    The second value says whether that happened.
    """
    try:
        store = Store(path)
        store.check()
        return store, False
    except sqlite3.DatabaseError as error:
        # Only this exact kind means damage. Others, such as "locked", are temporary.
        if type(error) is not sqlite3.DatabaseError:
            raise
    for name in (path.name, f"{path.name}-wal", f"{path.name}-shm"):
        path.with_name(name).unlink(missing_ok=True)
    return Store(path), True


class Store:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._copy: _VectorCopy | None = None
        self._copy_lock = threading.Lock()
        # Only this user should be able to open the folder on Mac and Linux.
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with self._connect() as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version > SCHEMA_VERSION:
                raise RuntimeError("This index was made by a newer version of FileFinder.")
            if version == 0:
                db.execute("PRAGMA journal_mode = WAL")
            for number, step in enumerate(_UPGRADES[version:], start=version + 1):
                db.executescript(f"BEGIN; {step} PRAGMA user_version = {number}; COMMIT;")

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, timeout=30)
        try:
            db.execute("PRAGMA foreign_keys = ON")
            # Safe with this journal mode, and much faster than waiting for the disk.
            db.execute("PRAGMA synchronous = NORMAL")
            # Overwrite deleted text instead of leaving it in the file.
            db.execute("PRAGMA secure_delete = ON")
            with db:
                yield db
        finally:
            db.close()

    def check(self) -> None:
        """Raise an error if the file is damaged."""
        with self._connect() as db:
            result = db.execute("PRAGMA quick_check(1)").fetchone()[0]
        if result != "ok":
            raise sqlite3.DatabaseError("The index is damaged.")

    # Folders

    def folders(self) -> list[Folder]:
        with self._connect() as db:
            rows = db.execute(
                """SELECT folders.id, folders.path, folders.problem, count(files.id)
                   FROM folders LEFT JOIN files ON files.folder_id = folders.id
                   GROUP BY folders.id ORDER BY folders.path"""
            )
            return [Folder(row[0], Path(row[1]), row[2], row[3]) for row in rows]

    def add_folder(self, path: Path) -> int:
        with self._connect() as db:
            row = db.execute(
                "INSERT INTO folders(path) VALUES (?) RETURNING id", (str(path),)
            ).fetchone()
            return int(row[0])

    def remove_folder(self, folder_id: int) -> bool:
        """Forget a folder. This deletes index data only, never the user's files."""
        with self._connect() as db:
            removed = db.execute("DELETE FROM folders WHERE id = ?", (folder_id,)).rowcount
        self._forget_leftovers()
        return removed > 0

    def erase_all(self) -> None:
        """Delete all app data. The user's own files are never touched."""
        with self._connect() as db:
            db.execute("DELETE FROM folders")
            db.execute("DELETE FROM settings")
        with self._connect() as db:
            # Rebuild the file, so it becomes small and holds nothing old.
            db.execute("VACUUM")
        self._forget_leftovers()

    def _forget_leftovers(self) -> None:
        with self._connect() as db:
            # Empty the side file too, so removed text does not linger there.
            db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()
        with self._copy_lock:
            self._copy = None

    def set_folder_problem(self, folder_id: int, problem: str) -> None:
        with self._connect() as db:
            db.execute("UPDATE folders SET problem = ? WHERE id = ?", (problem, folder_id))

    # Settings

    def setting(self, name: str, default: str) -> str:
        with self._connect() as db:
            row = db.execute("SELECT value FROM settings WHERE name = ?", (name,)).fetchone()
            return str(row[0]) if row else default

    def save_setting(self, name: str, value: str) -> None:
        with self._connect() as db:
            db.execute("INSERT OR REPLACE INTO settings VALUES (?, ?)", (name, value))

    # Files

    def files(self, folder_id: int) -> dict[str, FileRecord]:
        with self._connect() as db:
            rows = db.execute(
                """SELECT path, size, modified_ns, sha256, status, message
                   FROM files WHERE folder_id = ?""",
                (folder_id,),
            )
            return {row[0]: FileRecord(*row) for row in rows}

    def save_file(self, folder_id: int, record: FileRecord, chunks: Iterable[Chunk]) -> bool:
        """Replace everything known about a file. False if its folder was removed."""
        name = Path(record.path).name
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("SELECT 1 FROM folders WHERE id = ?", (folder_id,)).fetchone():
                return False
            db.execute("DELETE FROM files WHERE path = ?", (record.path,))
            file_id = db.execute(
                """INSERT INTO files(folder_id, path, name, size, modified_ns, sha256,
                                     status, message)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?) RETURNING id""",
                (
                    folder_id,
                    record.path,
                    name,
                    record.size,
                    record.modified_ns,
                    record.sha256,
                    record.status,
                    record.message,
                ),
            ).fetchone()[0]
            db.executemany(
                "INSERT INTO chunks(file_id, name, page, text) VALUES (?, ?, ?, ?)",
                ((file_id, name, chunk.page, chunk.text) for chunk in chunks),
            )
        return True

    def touch_file(self, record: FileRecord) -> None:
        """The date changed but the content did not, so keep the indexed text."""
        with self._connect() as db:
            db.execute(
                "UPDATE files SET size = ?, modified_ns = ? WHERE path = ?",
                (record.size, record.modified_ns, record.path),
            )

    def rename_file(self, old_path: str, record: FileRecord) -> bool:
        """The same file has a new name or place, so keep its text and meanings."""
        name = Path(record.path).name
        with self._connect() as db:
            row = db.execute(
                """UPDATE files SET path = ?, name = ?, size = ?, modified_ns = ?
                   WHERE path = ? RETURNING id""",
                (record.path, name, record.size, record.modified_ns, old_path),
            ).fetchone()
            if row is None:
                return False
            db.execute("UPDATE chunks SET name = ? WHERE file_id = ?", (name, row[0]))
        return True

    def location(self, file_id: int) -> tuple[Path, Path] | None:
        """The chosen folder and full path of a file."""
        with self._connect() as db:
            row = db.execute(
                """SELECT folders.path, files.path
                   FROM files JOIN folders ON folders.id = files.folder_id WHERE files.id = ?""",
                (file_id,),
            ).fetchone()
            return (Path(row[0]), Path(row[1])) if row else None

    def files_matching(self, filters: Filters) -> set[int] | None:
        """The files a search may show. None means every file."""
        if filters == Filters():
            return None
        with self._connect() as db:
            rows = db.execute(
                """SELECT id, name FROM files
                   WHERE (:folder IS NULL OR folder_id = :folder)
                   AND (:first IS NULL OR modified_ns >= :first)
                   AND (:before IS NULL OR modified_ns < :before)""",
                {
                    "folder": filters.folder_id,
                    "first": filters.modified_from_ns,
                    "before": filters.modified_before_ns,
                },
            )
            return {
                file_id
                for file_id, name in rows
                if not filters.extensions or Path(name).suffix.lower() in filters.extensions
            }

    def remove_files(self, paths: Iterable[str]) -> None:
        with self._connect() as db:
            db.executemany("DELETE FROM files WHERE path = ?", ((path,) for path in paths))

    def problems(self) -> list[FileRecord]:
        with self._connect() as db:
            rows = db.execute(
                """SELECT path, size, modified_ns, sha256, status, message
                   FROM files WHERE status != 'ok' ORDER BY path LIMIT 500"""
            )
            return [FileRecord(*row) for row in rows]

    # Meanings

    def use_model(self, model_id: str) -> None:
        """Numbers from different models cannot be mixed, so start again if it changed."""
        with self._connect() as db:
            if db.execute("SELECT model FROM state").fetchone()[0] != model_id:
                db.execute("DELETE FROM vectors")
                db.execute("UPDATE state SET model = ?", (model_id,))

    def count_without_vectors(self) -> int:
        with self._connect() as db:
            row = db.execute(
                "SELECT count(*) FROM chunks WHERE id NOT IN (SELECT chunk_id FROM vectors)"
            ).fetchone()
            return int(row[0])

    def chunks_without_vectors(self, after_id: int, limit: int) -> list[tuple[int, str]]:
        with self._connect() as db:
            return db.execute(
                """SELECT id, text FROM chunks
                   WHERE id > ? AND NOT EXISTS (SELECT 1 FROM vectors WHERE chunk_id = chunks.id)
                   ORDER BY id LIMIT ?""",
                (after_id, limit),
            ).fetchall()

    def save_vectors(self, parts: Sequence[Part], vectors: Vectors) -> None:
        # An invalid number would make comparisons meaningless. Zero never matches.
        vectors = np.nan_to_num(vectors, nan=0.0, posinf=0.0, neginf=0.0)
        with self._connect() as db:
            # A file can be removed while its meaning is being worked out.
            db.executemany(
                "INSERT OR REPLACE INTO vectors SELECT id, ?, ?, ? FROM chunks WHERE id = ?",
                (
                    (part.start, part.stop, vector.astype("<f4").tobytes(), part.chunk_id)
                    for part, vector in zip(parts, vectors, strict=True)
                ),
            )

    def _vector_copy(self) -> _VectorCopy:
        """All vectors, kept in memory because reading them for each search is slow."""
        with self._copy_lock, self._connect() as db:
            db.execute("BEGIN")
            changed = db.execute("SELECT vectors_changed FROM state").fetchone()[0]
            if self._copy is None or self._copy.changed != changed:
                rows = db.execute(
                    """SELECT chunks.file_id, chunk_id, start, stop, vector
                       FROM vectors JOIN chunks ON chunks.id = chunk_id
                       ORDER BY chunk_id, start"""
                ).fetchall()
                numbers = np.frombuffer(b"".join(row[4] for row in rows), dtype=np.float32)
                self._copy = _VectorCopy(
                    changed,
                    [row[:4] for row in rows],
                    numbers.reshape(len(rows), -1) if rows else numbers,
                )
            return self._copy

    # Search

    def find_words(
        self,
        terms: Sequence[str],
        limit: int,
        *,
        every: bool,
        allowed: set[int] | None = None,
    ) -> list[Match]:
        """Best passage per file. Text counts twice as much as the file name."""
        if not terms:
            return []
        best: dict[int, Match] = {}
        with self._connect() as db:
            ranked = db.execute(
                """SELECT chunks.file_id, chunks.id, -bm25(chunks_fts, 1.0, 0.5) AS score
                   FROM chunks_fts JOIN chunks ON chunks.id = chunks_fts.rowid
                   WHERE chunks_fts MATCH ?
                   ORDER BY score DESC, chunks.id""",
                (_expression(terms, every=every),),
            )
            for row in ranked:
                if allowed is not None and row[0] not in allowed:
                    continue
                best.setdefault(row[0], Match(*row))
                if len(best) == limit:
                    break
            ranked.close()
        return list(best.values())

    def find_meaning(
        self, query: Vectors, limit: int, min_score: float, allowed: set[int] | None = None
    ) -> list[Match]:
        """Best passage per file, by how close its meaning is to the question."""
        copy = self._vector_copy()
        if not copy.parts:
            return []
        # NumPy sometimes warns about invalid numbers here although every number is
        # valid and the result is right. Saved vectors are always checked first.
        with np.errstate(invalid="ignore"):
            scores = copy.vectors @ query
        best: dict[int, Match] = {}
        for index in np.argsort(-scores, kind="stable"):
            score = float(scores[index])
            # Written this way round so that an invalid score also stops the search.
            if not score >= min_score or len(best) == limit:
                break
            file_id, chunk_id, start, stop = copy.parts[index]
            if allowed is not None and file_id not in allowed:
                continue
            best.setdefault(file_id, Match(file_id, chunk_id, score, (start, stop)))
        return list(best.values())

    def passages(self, matches: Iterable[Match], terms: Sequence[str]) -> Iterator[Passage]:
        """What to show for each result, leaving out files that were just removed."""
        with self._connect() as db:
            for match in matches:
                passage = _passage(db, match, terms)
                if passage is not None:
                    yield passage

    def neighbours(self, chunk_id: int) -> list[int]:
        """The chunks just before and after this one in the same file."""
        with self._connect() as db:
            rows = db.execute(
                """SELECT id FROM chunks WHERE id IN (?, ?)
                   AND file_id = (SELECT file_id FROM chunks WHERE id = ?) ORDER BY id""",
                (chunk_id - 1, chunk_id + 1, chunk_id),
            )
            return [row[0] for row in rows]

    def whole_chunk(self, chunk_id: int) -> tuple[str, int | None, str] | None:
        """File name, page and full text."""
        with self._connect() as db:
            row = db.execute(
                """SELECT files.name, chunks.page, chunks.text
                   FROM chunks JOIN files ON files.id = chunks.file_id WHERE chunks.id = ?""",
                (chunk_id,),
            ).fetchone()
            return (row[0], row[1], row[2]) if row else None


def parse_query(query: str) -> list[str]:
    """Turn what the user typed into safe search terms.

    Every word goes inside quotes, so special search commands are just words.
    "Text in quotes" stays together as an exact phrase.
    """
    terms: list[str] = []
    for index, section in enumerate(unicodedata.normalize("NFKC", query).split('"')):
        words = re.findall(r"[^\W_]+", section)
        if index % 2 == 1:
            words = [" ".join(words)] if words else []
        terms.extend(f'"{word}"' for word in words)
    return list(dict.fromkeys(terms))[:MAX_QUERY_WORDS]


def _expression(terms: Sequence[str], *, every: bool) -> str:
    return (" AND " if every else " OR ").join(terms)


def highlight(text: str, terms: Sequence[str]) -> list[SnippetPart]:
    """Mark search words that also appear in a passage found by meaning."""
    words = "|".join(re.escape(term.strip('"')) for term in terms)
    if not words:
        return [SnippetPart(text, False)]
    sections = re.split(rf"(?<!\w)({words})(?!\w)", text, flags=re.IGNORECASE)
    return [
        SnippetPart(section, match=index % 2 == 1)
        for index, section in enumerate(sections)
        if section
    ]


def split_snippet(snippet: str) -> list[SnippetPart]:
    parts: list[SnippetPart] = []
    for index, section in enumerate(re.split(f"[{_MATCH_START}{_MATCH_END}]", snippet)):
        if section:
            parts.append(SnippetPart(section, match=index % 2 == 1))
    return parts


def _passage(db: sqlite3.Connection, match: Match, terms: Sequence[str]) -> Passage | None:
    """None if the file has just been removed."""
    row = db.execute(
        """SELECT files.id, files.name, files.path, chunks.page, files.modified_ns,
                  chunks.text
           FROM chunks JOIN files ON files.id = chunks.file_id WHERE chunks.id = ?""",
        (match.chunk_id,),
    ).fetchone()
    if row is None:
        return None
    if match.part is not None:
        start, stop = match.part
        text = ("…" if start else "") + row[5][start:stop]
        text += "…" if stop < len(row[5]) else ""
        snippet = highlight(text, terms)
    else:
        marked = db.execute(
            """SELECT snippet(chunks_fts, 0, ?, ?, '…', ?)
               FROM chunks_fts WHERE chunks_fts MATCH ? AND rowid = ?""",
            (
                _MATCH_START,
                _MATCH_END,
                SNIPPET_WORDS,
                _expression(terms, every=False),
                match.chunk_id,
            ),
        ).fetchone()
        if marked is None:
            return None
        snippet = split_snippet(marked[0])
    return Passage(row[0], row[1], row[2], row[3], row[4], snippet)
