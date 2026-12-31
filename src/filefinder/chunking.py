"""Splits pages into short passages that are easy to search and show."""

from collections.abc import Iterator
from dataclasses import dataclass

from filefinder.readers import Page

MAX_CHARS = 1000
OVERLAP_CHARS = 150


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
    start = 0
    while start < len(text):
        end = min(start + MAX_CHARS, len(text))
        if end < len(text):
            end = _best_break(text, start + MAX_CHARS // 2, end)
        chunk = text[start:end].strip()
        if chunk:
            yield chunk
        if end == len(text):
            return
        start = _overlap_start(text, end)


def _best_break(text: str, earliest: int, latest: int) -> int:
    for separator in ("\n\n", "\n", ". ", "? ", "! ", " "):
        position = text.rfind(separator, earliest, latest)
        if position != -1:
            return position + len(separator)
    return latest


def _overlap_start(text: str, end: int) -> int:
    """Step back a little, then forward to the start of a word."""
    for position in range(end - OVERLAP_CHARS, end):
        if text[position].isspace():
            return position + 1
    return end
