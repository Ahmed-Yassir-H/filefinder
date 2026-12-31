"""Meaning search, combined search and background learning."""

import os
import sqlite3
import time
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pytest

from conftest import FakeEmbedder
from filefinder import store as store_module
from filefinder.chunking import PART_CHARS, Chunk, split_parts
from filefinder.embedder import LazyEmbedder, Vectors
from filefinder.indexer import Indexer, Meaning, Stage
from filefinder.models import DEFAULT_MODEL
from filefinder.search import Mode, Searcher, without_common_words
from filefinder.store import FileRecord, Filters, Part, SnippetPart, Store, highlight


@pytest.fixture
def folder_id(store: Store) -> int:
    return store.add_folder(Path("/fake"))


def save(store: Store, folder_id: int, name: str, *texts: str, learn: bool = True) -> None:
    chunks = [Chunk(page, text) for page, text in enumerate(texts, start=1)]
    assert store.save_file(folder_id, FileRecord(f"/fake/{name}", 1, 1, name, "ok"), chunks)
    if learn:
        learn_all(store)


def learn_all(store: Store) -> None:
    for chunk_id, text in store.chunks_without_vectors(0, 1000):
        spans = split_parts(text)
        vectors = FakeEmbedder().embed_passages([text[start:stop] for start, stop in spans])
        store.save_vectors([Part(chunk_id, *span) for span in spans], vectors)


def names(searcher: Searcher, query: str, mode: Mode = Mode.COMBINED) -> list[str]:
    return [hit.name for hit in searcher.search(query, mode).hits]


# Searching


def test_finds_a_file_by_meaning_with_no_shared_words(
    store: Store, folder_id: int, embedder: FakeEmbedder
) -> None:
    save(store, folder_id, "1234.pdf", "Welcome", "Motor insurance certificate")
    save(store, folder_id, "b.txt", "flour and water")
    results = Searcher(store, embedder).search("vehicle cover")
    (hit,) = results.hits
    assert (hit.name, hit.page) == ("1234.pdf", 2)
    assert (hit.by_words, hit.by_meaning) == (False, True)
    assert names(Searcher(store, embedder), "vehicle cover", Mode.KEYWORD) == []


def test_exact_words_and_meaning_strengthen_each_other(
    store: Store, folder_id: int, embedder: FakeEmbedder
) -> None:
    save(store, folder_id, "meaning.txt", "motor cover")
    save(store, folder_id, "both.txt", "car insurance and other things such as pets")
    hits = Searcher(store, embedder).search("car insurance").hits
    assert [hit.name for hit in hits] == ["both.txt", "meaning.txt"]
    assert (hits[0].by_words, hits[0].by_meaning) == (True, True)


def test_exact_code_is_found_when_meaning_has_no_idea(
    store: Store, folder_id: int, embedder: FakeEmbedder
) -> None:
    save(store, folder_id, "a.txt", "Reference HL-20391")
    assert names(Searcher(store, embedder), "HL-20391") == ["a.txt"]


def test_unrelated_question_finds_nothing(
    store: Store, folder_id: int, embedder: FakeEmbedder
) -> None:
    save(store, folder_id, "a.txt", "this is where the bread is")
    results = Searcher(store, embedder).search("where is my passport and bread knife holder?")
    assert [hit.name for hit in results.hits] == ["a.txt"]
    assert Searcher(store, embedder).search("where is my passport?").hits == []


def test_common_words_alone_do_not_match_without_a_model(store: Store, folder_id: int) -> None:
    save(store, folder_id, "a.txt", "The crust is dark", learn=False)
    save(store, folder_id, "b.txt", "Motor insurance", learn=False)
    results = Searcher(store, None).search("where is my motor cover")
    assert [hit.name for hit in results.hits] == ["b.txt"]
    assert not results.used_meaning
    assert without_common_words(['"where"', '"is"']) == ['"where"', '"is"']


def test_partial_words_help_only_while_meanings_are_missing(
    store: Store, folder_id: int, embedder: FakeEmbedder
) -> None:
    save(store, folder_id, "a.txt", "passport office", learn=False)
    searcher = Searcher(store, embedder)
    assert names(searcher, "passport renewal") == ["a.txt"]
    learn_all(store)
    assert names(searcher, "passport renewal") == []


def test_broken_model_falls_back_to_exact_words(store: Store, folder_id: int) -> None:
    class Broken(FakeEmbedder):
        def embed_query(self, text: str) -> Vectors:
            raise OSError("damaged model")

    save(store, folder_id, "a.txt", "motor insurance")
    results = Searcher(store, Broken()).search("motor")
    assert [hit.name for hit in results.hits] == ["a.txt"]
    assert not results.used_meaning


def test_snippet_shows_the_part_that_matched(
    store: Store, folder_id: int, embedder: FakeEmbedder
) -> None:
    filler = "Nothing to see here. " * 25
    save(store, folder_id, "a.txt", f"{filler}Pets are allowed. {filler}")
    (hit,) = Searcher(store, embedder).search("dog").hits
    text = "".join(part.text for part in hit.snippet)
    assert "Pets are allowed." in text
    assert len(text) <= PART_CHARS + 2
    assert text.startswith("…") and text.endswith("…")


def test_highlight_marks_whole_words_only() -> None:
    assert highlight("A car in a cartoon", ['"CAR"']) == [
        SnippetPart("A ", False),
        SnippetPart("car", True),
        SnippetPart(" in a cartoon", False),
    ]
    assert highlight("(a+b)", ['"a+b"'])[1] == SnippetPart("a+b", True)


def test_evidence_includes_the_pages_around_the_best_one(
    store: Store, folder_id: int, embedder: FakeEmbedder
) -> None:
    save(store, folder_id, "a.pdf", "one", "two", "motor insurance", "four", "five")
    save(store, folder_id, "b.txt", "a car")
    save(store, folder_id, "c.txt", "bread")
    searcher = Searcher(store, embedder)

    def pages(limit: int) -> list[tuple[str, int | None]]:
        found = searcher.evidence("vehicle cover", Mode.COMBINED, Filters(), limit)
        return [(item.name, item.page) for item in found]

    # Neighbours never come from another file.
    assert pages(5) == [("a.pdf", 3), ("a.pdf", 2), ("a.pdf", 4), ("b.txt", 1)]
    assert pages(2) == [("a.pdf", 3), ("a.pdf", 2)]


# Storing meanings


def test_search_notices_new_and_removed_files(
    store: Store, folder_id: int, embedder: FakeEmbedder
) -> None:
    searcher = Searcher(store, embedder)
    save(store, folder_id, "a.txt", "motor")
    assert names(searcher, "vehicle") == ["a.txt"]
    save(store, folder_id, "b.txt", "car")
    assert sorted(names(searcher, "vehicle")) == ["a.txt", "b.txt"]
    store.remove_files(["/fake/a.txt"])
    assert names(searcher, "vehicle") == ["b.txt"]
    store.remove_folder(folder_id)
    assert names(searcher, "vehicle") == []


def test_another_model_starts_again(store: Store, folder_id: int) -> None:
    store.use_model("one")
    save(store, folder_id, "a.txt", "motor")
    store.use_model("one")
    assert store.count_without_vectors() == 0
    store.use_model("two")
    assert store.count_without_vectors() == 1


def test_meaning_of_a_removed_file_is_not_saved(store: Store, folder_id: int) -> None:
    save(store, folder_id, "a.txt", "motor", learn=False)
    ((chunk_id, _),) = store.chunks_without_vectors(0, 10)
    store.remove_files(["/fake/a.txt"])
    store.save_vectors([Part(chunk_id, 0, 5)], np.ones((1, 5), dtype=np.float32))
    assert store.find_meaning(np.ones(5, dtype=np.float32), 10, -1) == []


def test_invalid_numbers_never_match(store: Store, folder_id: int) -> None:
    save(store, folder_id, "bad.txt", "motor", learn=False)
    save(store, folder_id, "good.txt", "car", learn=False)
    parts = [Part(chunk_id, 0, 3) for chunk_id, _ in store.chunks_without_vectors(0, 10)]
    store.save_vectors(parts, np.array([[np.nan, np.inf], [1, 0]], dtype=np.float32))
    matches = store.find_meaning(np.array([1, 0], dtype=np.float32), 10, 0.3)
    assert [match.score for match in matches] == [1.0]


def test_index_from_milestone_2_is_upgraded_without_losing_text(tmp_path: Path) -> None:
    path = tmp_path / "old.db"
    db = sqlite3.connect(path)
    db.executescript(store_module._UPGRADES[0])
    db.executescript(
        """INSERT INTO folders(path) VALUES ('/fake');
           INSERT INTO files VALUES (1, 1, '/fake/a.txt', 'a.txt', 1, 1, 'x', 'ok', '');
           INSERT INTO chunks VALUES (1, 1, 'a.txt', NULL, 'motor insurance');
           PRAGMA user_version = 1;"""
    )
    db.close()
    store = Store(path)
    assert names(Searcher(store, None), "motor insurance") == ["a.txt"]
    learn_all(store)
    assert names(Searcher(store, FakeEmbedder()), "vehicle cover") == ["a.txt"]


# Learning in the background


def wait_until_idle(indexer: Indexer) -> None:
    deadline = time.monotonic() + 30
    while indexer.progress().stage is not Stage.IDLE:
        assert time.monotonic() < deadline, "indexing took too long"
        time.sleep(0.01)


def test_indexer_learns_new_files(
    store: Store, docs: Path, data_dir: Path, embedder: FakeEmbedder
) -> None:
    (docs / "a.txt").write_text("motor " * 2000, encoding="utf-8")
    store.add_folder(docs)
    indexer = Indexer(store, data_dir, embedder)
    indexer.start()
    try:
        wait_until_idle(indexer)
        assert store.count_without_vectors() == 0
        assert names(Searcher(store, embedder), "vehicle") == ["a.txt"]
    finally:
        indexer.stop()


def test_failing_model_is_reported_and_words_still_work(
    store: Store, docs: Path, data_dir: Path
) -> None:
    class Broken(FakeEmbedder):
        def embed_passages(self, texts: Sequence[str]) -> Vectors:
            raise OSError("damaged model")

    (docs / "a.txt").write_text("motor", encoding="utf-8")
    store.add_folder(docs)
    indexer = Indexer(store, data_dir, Broken())
    indexer.start()
    try:
        wait_until_idle(indexer)
        assert indexer.progress().meaning is Meaning.FAILED
        assert names(Searcher(store, None), "motor") == ["a.txt"]
    finally:
        indexer.stop()


def test_missing_model_is_reported(store: Store, data_dir: Path) -> None:
    assert Indexer(store, data_dir, None).progress().meaning is Meaning.NOT_INSTALLED


# The real model. GitHub always runs these. Elsewhere they need scripts/get_model.py.

needs_model = pytest.mark.skipif(
    not DEFAULT_MODEL.is_installed() and "CI" not in os.environ,
    reason="the model is not downloaded",
)


@pytest.fixture(scope="module")
def real() -> LazyEmbedder:
    return LazyEmbedder(DEFAULT_MODEL)


@needs_model
def test_real_model_understands_english_and_malay(real: LazyEmbedder) -> None:
    passages = real.embed_passages(
        [
            "Certificate of motor insurance. Your car is covered.",
            "Mix flour, water and starter, then bake.",
            "Jumlah bayaran elektrik bulan Mei ialah RM 128.40.",
        ]
    )
    assert np.allclose(np.linalg.norm(passages, axis=1), 1, atol=1e-5)
    for question, answer in (
        ("vehicle protection policy", 0),
        ("insurans kereta", 0),
        ("resipi roti", 1),
        ("power bill", 2),
    ):
        assert int(np.argmax(passages @ real.embed_query(question))) == answer, question


@needs_model
def test_real_model_gives_the_same_result_alone_or_in_a_group(real: LazyEmbedder) -> None:
    short, long = "A car", "A much longer sentence about many different things. " * 5
    alone = real.embed_passages([short])[0]
    grouped = real.embed_passages([short, long])[0]
    assert np.array_equal(alone, grouped)


@needs_model
def test_real_model_never_uses_the_network(
    real: LazyEmbedder,
    store: Store,
    folder_id: int,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    attempts: list[object] = []

    def refuse(*details: object, **_: object) -> None:
        # Recorded as well as refused, because the app survives a failing model.
        attempts.append(details)
        raise OSError("no network in this test")

    monkeypatch.setattr("socket.socket.connect", refuse)
    monkeypatch.setattr("socket.getaddrinfo", refuse)
    save(store, folder_id, "a.txt", "motor insurance", learn=False)
    ((chunk_id, text),) = store.chunks_without_vectors(0, 1)
    vectors = LazyEmbedder(DEFAULT_MODEL).embed_passages([text])
    store.save_vectors([Part(chunk_id, 0, len(text))], vectors)
    results = Searcher(store, real).search("insurans kereta")
    assert [hit.name for hit in results.hits] == ["a.txt"]
    assert results.used_meaning
    assert attempts == []
