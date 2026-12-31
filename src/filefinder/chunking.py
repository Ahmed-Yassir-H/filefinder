"""Splits pages into short passages that are easy to search and show."""

from collections.abc import Iterator
from dataclasses import dataclass

from filefinder.readers import Page

MAX_CHARS = 1000
OVERLAP_CHARS = 150

# The model reads only a short text at once, so each chunk is split into parts.
PART_CHARS = 300
PART_OVERLAP_CHARS = 60


@dataclass(frozen=True)
class Chunk:
    page: int | None
    text: str


def chunk_pages(pages: list[Page]) -> Iterator[Chunk]:
    """Chunks never cross pages, so each one has a single correct page number."""
    for page in pages:
        for text in split_text(page.text):
            yield Chunk(page.number, text)


def split_text(text: str) -> Iterator[str]:
    """Cut at natural breaks. Neighbours overlap, so a cut cannot hide a phrase."""
    for start, stop in _spans(text, MAX_CHARS, OVERLAP_CHARS):
        yield text[start:stop]


def split_parts(text: str) -> list[tuple[int, int]]:
    """Where each part of a chunk starts and stops."""
    return list(_spans(text, PART_CHARS, PART_OVERLAP_CHARS))


def _spans(text: str, size: int, overlap: int) -> Iterator[tuple[int, int]]:
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            end = _best_break(text, start + size // 2, end)
        piece = text[start:end]
        if piece.strip():
            yield (
                start + len(piece) - len(piece.lstrip()),
                end - len(piece) + len(piece.rstrip()),
            )
        if end == len(text):
            return
        start = _overlap_start(text, end, overlap)


def _best_break(text: str, earliest: int, latest: int) -> int:
    for separator in ("\n\n", "\n", ". ", "? ", "! ", " "):
        position = text.rfind(separator, earliest, latest)
        if position != -1:
            return position + len(separator)
    return latest


def _overlap_start(text: str, end: int, overlap: int) -> int:
    """Step back a little, then forward to the start of a word."""
    for position in range(end - overlap, end):
        if text[position].isspace():
            return position + 1
    return end
