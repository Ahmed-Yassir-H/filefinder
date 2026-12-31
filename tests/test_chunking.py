"""Splitting text into passages."""

from itertools import pairwise

import pytest

from filefinder.chunking import MAX_CHARS, Chunk, chunk_pages, split_text
from filefinder.readers import Page


def test_short_text_stays_whole() -> None:
    assert list(split_text("Hello there.")) == ["Hello there."]


def test_empty_text_gives_nothing() -> None:
    assert list(split_text("")) == []


def test_chunks_keep_their_own_page() -> None:
    pages = [Page(1, "One"), Page(2, ""), Page(3, "Three")]
    assert list(chunk_pages(pages)) == [Chunk(1, "One"), Chunk(3, "Three")]


def test_long_text_loses_no_words_and_never_cuts_one() -> None:
    words = [f"word{number}" for number in range(2000)]
    chunks = list(split_text(" ".join(words)))
    found = [word for chunk in chunks for word in chunk.split()]
    assert all(len(chunk) <= MAX_CHARS for chunk in chunks)
    assert list(dict.fromkeys(found)) == words


def test_neighbours_overlap() -> None:
    chunks = list(split_text(" ".join(f"word{number}" for number in range(500))))
    for first, second in pairwise(chunks):
        assert second.split()[0] in first.split()


def test_prefers_to_cut_between_paragraphs() -> None:
    first = "a" * 700
    assert next(split_text(f"{first}\n\n{'b ' * 400}")) == first


@pytest.mark.parametrize("length", [MAX_CHARS, MAX_CHARS + 1, 50_000])
def test_text_without_spaces_still_finishes(length: int) -> None:
    assert "".join(split_text("x" * length)) == "x" * length
