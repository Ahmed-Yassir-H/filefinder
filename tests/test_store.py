"""Keyword search and the index file."""

import os
import sqlite3
from pathlib import Path

import pytest

from filefinder.chunking import Chunk
from filefinder.search import Searcher, SearchResults
from filefinder.store import FileRecord, SnippetPart, Store, open_store, parse_query


@pytest.fixture
def folder_id(store: Store) -> int:
    return store.add_folder(Path("/fake"))


def save(store: Store, folder_id: int, name: str, *texts: str) -> None:
    chunks = [Chunk(page, text) for page, text in enumerate(texts, start=1)]
    assert store.save_file(folder_id, FileRecord(f"/fake/{name}", 1, 1, name, "ok"), chunks)


def search(store: Store, query: str, limit: int = 20) -> SearchResults:
    return Searcher(store, None).search(query, limit=limit)


def names(store: Store, query: str) -> list[str]:
    return [hit.name for hit in search(store, query).hits]


def test_finds_the_right_file_page_and_words(store: Store, folder_id: int) -> None:
    save(store, folder_id, "1234.pdf", "Welcome", "Your policy number is HL-MOTOR-20391.")
    save(store, folder_id, "other.pdf", "Nothing relevant")
    (hit,) = search(store, "hl-motor-20391").hits
    assert (hit.name, hit.page) == ("1234.pdf", 2)
    assert [part.text for part in hit.snippet if part.match] == ["HL", "MOTOR", "20391"]


def test_ignores_capitals_and_accents(store: Store, folder_id: int) -> None:
    save(store, folder_id, "a.txt", "Résumé for the CAFÉ")
    assert names(store, "resume cafe") == ["a.txt"]


def test_finds_file_names_too(store: Store, folder_id: int) -> None:
    save(store, folder_id, "tenancy_agreement.pdf", "Hello")
    assert names(store, "tenancy") == ["tenancy_agreement.pdf"]


def test_each_file_appears_once_with_its_best_passage(store: Store, folder_id: int) -> None:
    save(store, folder_id, "a.pdf", "car " + "filler " * 100, "car car car", "nothing")
    (hit,) = search(store, "car").hits
    assert hit.page == 2


def test_a_long_file_does_not_hide_other_files(store: Store, folder_id: int) -> None:
    save(store, folder_id, "long.pdf", *["apple"] * 1000)
    save(store, folder_id, "short.pdf", "apple and many other fruits in a longer sentence")
    assert set(names(store, "apple")) == {"long.pdf", "short.pdf"}


def test_falls_back_to_some_of_the_words_and_says_so(store: Store, folder_id: int) -> None:
    save(store, folder_id, "a.txt", "The insurance letter")
    results = search(store, "where is my insurance letter")
    assert [hit.name for hit in results.hits] == ["a.txt"]
    assert not results.all_words
    assert search(store, "insurance letter").all_words


def test_quotes_find_an_exact_phrase(store: Store, folder_id: int) -> None:
    save(store, folder_id, "right.txt", "a red car")
    save(store, folder_id, "wrong.txt", "a car painted red")
    assert names(store, '"red car"') == ["right.txt"]


@pytest.mark.parametrize(
    "query",
    ["", "   ", "***", '"', '""', "' OR 1=1 --", "NEAR(", "text:", "a AND", "^x", "\x00"],
)
def test_special_characters_never_cause_an_error(store: Store, folder_id: int, query: str) -> None:
    save(store, folder_id, "a.txt", "plain words")
    search(store, query)


def test_search_commands_are_treated_as_words() -> None:
    assert parse_query('cat NOT dog "exact phrase"') == [
        '"cat"',
        '"NOT"',
        '"dog"',
        '"exact phrase"',
    ]


def test_limit(store: Store, folder_id: int) -> None:
    for number in range(5):
        save(store, folder_id, f"{number}.txt", "same words")
    assert len(search(store, "same", limit=3).hits) == 3


def test_snippet_text_is_kept_exactly(store: Store, folder_id: int) -> None:
    save(store, folder_id, "a.txt", "<b>bold</b> move")
    assert search(store, "move").hits[0].snippet == [
        SnippetPart("<b>bold</b> ", False),
        SnippetPart("move", True),
    ]


def test_saving_again_replaces_old_text(store: Store, folder_id: int) -> None:
    save(store, folder_id, "a.txt", "old words")
    save(store, folder_id, "a.txt", "new words")
    assert names(store, "old") == []
    assert names(store, "new") == ["a.txt"]


def test_removing_a_folder_erases_its_text_from_disk(store: Store, folder_id: int) -> None:
    other = store.add_folder(Path("/other"))
    save(store, folder_id, "a.txt", "zanzibarsecret " * 50)
    store.save_file(other, FileRecord("/other/b.txt", 1, 1, "b", "ok"), [Chunk(None, "kept")])

    def on_disk(text: bytes) -> bool:
        return any(text in file.read_bytes().lower() for file in store.path.parent.iterdir())

    assert on_disk(b"zanzibarsecret")
    assert store.remove_folder(folder_id)
    assert not on_disk(b"zanzibarsecret")
    assert names(store, "zanzibarsecret") == []
    assert names(store, "kept") == ["b.txt"]


def test_a_removed_folder_cannot_gain_files(store: Store, folder_id: int) -> None:
    store.remove_folder(folder_id)
    record = FileRecord("/fake/a.txt", 1, 1, "a", "ok")
    assert not store.save_file(folder_id, record, [Chunk(None, "late")])
    assert search(store, "late").hits == []


def test_index_from_a_newer_version_is_refused(store: Store) -> None:
    db = sqlite3.connect(store.path)
    db.execute("PRAGMA user_version = 999")
    db.close()
    with pytest.raises(RuntimeError, match="newer version"):
        Store(store.path)


@pytest.mark.parametrize("damage", ["not a database", "middle"])
def test_damaged_index_is_replaced(store: Store, folder_id: int, damage: str) -> None:
    for number in range(200):
        save(store, folder_id, f"{number}.txt", "words " * 100)
    path = store.path
    content = bytearray(path.read_bytes())
    if damage == "middle":
        content[8192:40960] = os.urandom(32768)
    else:
        content[:4096] = b"x" * 4096
    path.write_bytes(content)

    fresh, was_reset = open_store(path)
    assert was_reset
    assert fresh.folders() == []
    new_id = fresh.add_folder(Path("/fake"))
    save(fresh, new_id, "a.txt", "works again")
    assert names(fresh, "works") == ["a.txt"]


def test_healthy_index_is_kept(store: Store, folder_id: int) -> None:
    save(store, folder_id, "a.txt", "words")
    same, was_reset = open_store(store.path)
    assert not was_reset
    assert names(same, "words") == ["a.txt"]


def test_busy_index_is_never_thrown_away(
    store: Store, folder_id: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    def busy(_: Store) -> None:
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(Store, "check", busy)
    with pytest.raises(sqlite3.OperationalError):
        open_store(store.path)
    assert len(store.folders()) == 1
