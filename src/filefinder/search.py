"""Answers a question by combining exact words with meaning."""

import logging
from dataclasses import dataclass
from enum import StrEnum

from filefinder.embedder import Embedder
from filefinder.store import Filters, Match, SnippetPart, Store, parse_query

log = logging.getLogger(__name__)

# How many files each way of searching may suggest before they are combined.
CANDIDATES = 50
# The usual value for Reciprocal Rank Fusion. Larger means ranks matter less.
RANK_SMOOTHING = 60

# Chosen with the practice questions in evaluation/practice.py. Passages less
# similar than this count as unrelated. The right value depends on the model.
MIN_SIMILARITY = 0.325
# A file containing every word counts more than one with a similar meaning.
WORDS_WEIGHT = 2.0
MEANING_WEIGHT = 1.0

# Common words say nothing about the topic, so they are ignored when a passage
# does not have to contain every word.
COMMON_WORDS = frozenset(
    """
    a about am an and any are as at be been by can could did do does for from get got had has
    have how i if in is it its may me my need of on or our shall should so tell that the their
    them there these they this those to was we were what when where which who whom whose why
    will with would you your
    ada adakah aku anda apa apakah atau bagaimana bagi berapa bila bilakah boleh dalam dan dari
    daripada dengan di dia ialah ini itu juga kami ke kepada kita mana manakah mengapa mereka
    oleh pada perlu saya siapa siapakah sila tentang untuk yang
    """.split()
)


class Mode(StrEnum):
    COMBINED = "combined"
    KEYWORD = "keyword"
    MEANING = "meaning"


@dataclass(frozen=True)
class Hit:
    file_id: int
    name: str
    path: str
    page: int | None
    modified_ms: int
    snippet: list[SnippetPart]
    by_words: bool
    by_meaning: bool


@dataclass(frozen=True)
class SearchResults:
    hits: list[Hit]
    all_words: bool  # True when the keyword results contain every word
    used_meaning: bool


@dataclass(frozen=True)
class Evidence:
    """A whole passage that an AI answer may use as its source."""

    file_id: int
    name: str
    page: int | None
    text: str


@dataclass(frozen=True)
class _Ranking:
    matches: list[tuple[Match, bool, bool]]  # match, by words, by meaning
    terms: list[str]
    all_words: bool
    used_meaning: bool


class Searcher:
    def __init__(self, store: Store, embedder: Embedder | None) -> None:
        self._store = store
        self._embedder = embedder

    def search(
        self,
        query: str,
        mode: Mode = Mode.COMBINED,
        limit: int = 20,
        filters: Filters | None = None,
    ) -> SearchResults:
        ranking = self._rank(query, mode, filters or Filters())
        hits: list[Hit] = []
        for match, by_words, by_meaning in ranking.matches:
            passage = self._store.passage(match, ranking.terms)
            if passage is not None:
                hits.append(
                    Hit(
                        passage.file_id,
                        passage.name,
                        passage.path,
                        passage.page,
                        passage.modified_ns // 1_000_000,
                        passage.snippet,
                        by_words,
                        by_meaning,
                    )
                )
            if len(hits) == limit:
                break
        return SearchResults(hits, ranking.all_words, ranking.used_meaning)

    def evidence(self, query: str, mode: Mode, filters: Filters, limit: int) -> list[Evidence]:
        """Passages good enough to base an answer on, best first."""
        ranking = self._rank(query, mode, filters)
        # Sharing only some words with the question is too weak to prove anything.
        strong = [
            match for match, _, by_meaning in ranking.matches if ranking.all_words or by_meaning
        ]
        chunks = [(match.file_id, match.chunk_id) for match in strong]
        if strong:
            # The answer is often on the page before or after the best passage.
            best = strong[0]
            chunks[1:1] = [(best.file_id, near) for near in self._store.neighbours(best.chunk_id)]
        found = []
        for file_id, chunk_id in chunks[:limit]:
            chunk = self._store.whole_chunk(chunk_id)
            if chunk is not None:
                found.append(Evidence(file_id, *chunk))
        return found

    def _rank(self, query: str, mode: Mode, filters: Filters) -> _Ranking:
        terms = parse_query(query)
        if not terms:
            return _Ranking([], [], all_words=False, used_meaning=False)
        allowed = self._store.files_matching(filters)
        meanings = None if mode is Mode.KEYWORD else self._find_meaning(query, allowed)
        words: list[Match] = []
        if mode is not Mode.MEANING:
            words = self._store.find_words(terms, CANDIDATES, every=True, allowed=allowed)
        all_words = bool(words)
        terms = without_common_words(terms)
        if mode is not Mode.MEANING and not words and self._some_words_are_enough(meanings):
            words = self._store.find_words(terms, CANDIDATES, every=False, allowed=allowed)

        return _Ranking(
            _combine(words, meanings or []), terms, all_words, used_meaning=meanings is not None
        )

    def _find_meaning(self, query: str, allowed: set[int] | None) -> list[Match] | None:
        """None when there is no working model, so only exact words can be used."""
        if self._embedder is None:
            return None
        try:
            vector = self._embedder.embed_query(query.strip())
        except Exception:
            log.warning("The model could not be used. Searching for exact words only.")
            return None
        return self._store.find_meaning(vector, CANDIDATES, MIN_SIMILARITY, allowed)

    def _some_words_are_enough(self, meanings: list[Match] | None) -> bool:
        """Matching only some words is weak evidence, and made results worse in tests.

        It is used only when meaning search cannot answer yet.
        """
        if meanings is None:
            return True
        return not meanings and self._store.count_without_vectors() > 0


def _combine(words: list[Match], meanings: list[Match]) -> list[tuple[Match, bool, bool]]:
    """Reciprocal Rank Fusion: points for being near the top of either list."""
    points: dict[int, float] = {}
    best: dict[int, tuple[float, Match]] = {}
    for weight, matches in ((WORDS_WEIGHT, words), (MEANING_WEIGHT, meanings)):
        for rank, match in enumerate(matches, start=1):
            share = weight / (RANK_SMOOTHING + rank)
            points[match.file_id] = points.get(match.file_id, 0.0) + share
            # Show the passage from whichever list gave this file more points.
            if match.file_id not in best or share > best[match.file_id][0]:
                best[match.file_id] = (share, match)
    in_words = {match.file_id for match in words}
    in_meanings = {match.file_id for match in meanings}
    return [
        (best[file_id][1], file_id in in_words, file_id in in_meanings)
        for file_id in sorted(points, key=lambda file_id: -points[file_id])
    ]


def without_common_words(terms: list[str]) -> list[str]:
    """Drop words like "where" and "my", unless nothing else would be left."""
    return [term for term in terms if term.strip('"').casefold() not in COMMON_WORDS] or terms
