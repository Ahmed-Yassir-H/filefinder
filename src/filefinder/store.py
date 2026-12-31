"""The search index: one SQLite file holding folders, files and text chunks."""

import re
import sqlite3
import unicodedata
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from filefinder.chunking import Chunk

SCHEMA_VERSION = 1
MAX_QUERY_WORDS = 32
SNIPPET_WORDS = 40

# These mark matching words in a snippet. Readers strip control characters from
# documents, so a document can never contain them itself.
_MATCH_START = "\x02"
_MATCH_END = "\x03"

_SCHEMA = """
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
"""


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
class Hit:
    file_id: int
    name: str
    path: str
    page: int | None
    snippet: list[SnippetPart]


@dataclass(frozen=True)
class SearchResults:
    hits: list[Hit]
    all_words: bool  # False when no passage had every word, so any word counted


class Store:
    def __init__(self, path: Path) -> None:
        self.path = path
        # Only this user should be able to open the folder on Mac and Linux.
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with self._connect() as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                db.execute("PRAGMA journal_mode = WAL")
                db.executescript(
                    f"BEGIN; {_SCHEMA} PRAGMA user_version = {SCHEMA_VERSION}; COMMIT;"
                )
            elif version != SCHEMA_VERSION:
                raise RuntimeError("This index was made by a different version of FileFinder.")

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
        with self._connect() as db:
            # Empty the side file too, so removed text does not linger there.
            db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()
        return removed > 0

    def set_folder_problem(self, folder_id: int, problem: str) -> None:
        with self._connect() as db:
            db.execute("UPDATE folders SET problem = ? WHERE id = ?", (problem, folder_id))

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

    # Search

    def search(self, query: str, limit: int = 20) -> SearchResults:
        """Exact keyword search. Each file appears once, with its best passage."""
        terms = parse_query(query)
        if not terms:
            return SearchResults([], True)
        with self._connect() as db:
            hits = _find(db, " AND ".join(terms), limit)
            if hits or len(terms) == 1:
                return SearchResults(hits, True)
            return SearchResults(_find(db, " OR ".join(terms), limit), False)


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


def _find(db: sqlite3.Connection, expression: str, limit: int) -> list[Hit]:
    # Best passage per file. Text counts twice as much as the file name.
    best: dict[int, int] = {}
    ranked = db.execute(
        """SELECT chunks.file_id, chunks.id
           FROM chunks_fts JOIN chunks ON chunks.id = chunks_fts.rowid
           WHERE chunks_fts MATCH ?
           ORDER BY bm25(chunks_fts, 1.0, 0.5), chunks.id""",
        (expression,),
    )
    for file_id, chunk_id in ranked:
        best.setdefault(file_id, chunk_id)
        if len(best) == limit:
            break
    ranked.close()

    hits: list[Hit] = []
    for file_id, chunk_id in best.items():
        name, path, page, snippet = db.execute(
            """SELECT files.name, files.path, chunks.page,
                      snippet(chunks_fts, 0, ?, ?, '…', ?)
               FROM chunks_fts
               JOIN chunks ON chunks.id = chunks_fts.rowid
               JOIN files ON files.id = chunks.file_id
               WHERE chunks_fts MATCH ? AND chunks_fts.rowid = ?""",
            (_MATCH_START, _MATCH_END, SNIPPET_WORDS, expression, chunk_id),
        ).fetchone()
        hits.append(Hit(file_id, name, path, page, split_snippet(snippet)))
    return hits


def split_snippet(snippet: str) -> list[SnippetPart]:
    parts: list[SnippetPart] = []
    for index, section in enumerate(re.split(f"[{_MATCH_START}{_MATCH_END}]", snippet)):
        if section:
            parts.append(SnippetPart(section, match=index % 2 == 1))
    return parts
