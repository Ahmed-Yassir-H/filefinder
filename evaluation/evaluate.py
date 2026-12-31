"""Compares keyword, meaning and combined search on the practice questions.

Usage: uv run python evaluation/evaluate.py [--all-models]
"""

import argparse
import statistics
import tempfile
import time
from pathlib import Path

from filefinder.chunking import chunk_pages, split_parts
from filefinder.embedder import OnnxEmbedder
from filefinder.models import CANDIDATES, DEFAULT_MODEL, Model
from filefinder.readers import Page
from filefinder.search import Hit, Mode, Searcher
from filefinder.store import FileRecord, Part, Store
from practice import DOCUMENTS, QUESTIONS, Question

# Real letters have text that says nothing about their topic. Adding some makes
# pages longer and checks that an answer is found when it is not at the top.
FILLER = (
    "This page was produced by an automatic system. If you received it by mistake, please return "
    "it to the sender. Keep a copy for your records. Our office is open from Monday to Friday, "
    "except on public holidays. Sila simpan salinan ini untuk rujukan anda. Some sections may not "
    "apply to every reader. Information can change without notice, so check that you have the "
    "newest version. Page numbers are printed at the bottom. Thank you for your patience and for "
    "helping us to reduce the amount of paper that we use. Untuk maklumat lanjut, hubungi kaunter "
    "kami pada waktu pejabat. "
)


def add_document(store: Store, embedder: OnnxEmbedder, name: str, texts: list[str]) -> None:
    pages = [Page(number, text) for number, text in enumerate(texts, start=1)]
    record = FileRecord(f"/practice/{name}", 1, 1, name, "ok")
    store.save_file(store.folders()[0].id, record, chunk_pages(pages))
    for chunk_id, text in store.chunks_without_vectors(0, 10_000):
        spans = split_parts(text)
        vectors = embedder.embed_passages([text[start:stop] for start, stop in spans])
        store.save_vectors([Part(chunk_id, *span) for span in spans], vectors)


def build(folder: Path, embedder: OnnxEmbedder, *, long_pages: bool) -> Store:
    store = Store(folder / "index.db")
    store.add_folder(Path("/practice"))
    store.use_model(embedder.id)
    for name, texts in DOCUMENTS.items():
        if long_pages:
            texts = [f"{FILLER}{text}\n{FILLER[:300]}" for text in texts]
        add_document(store, embedder, name, texts)
    return store


def place(hits: list[Hit], question: Question) -> int:
    """Position of the right file, counting from 1. 0 means it is missing."""
    return next((i for i, hit in enumerate(hits, start=1) if hit.name == question.answer), 0)


def measure(searcher: Searcher, mode: Mode) -> str:
    places: list[int] = []
    pages_right = 0
    refused = 0
    times: list[float] = []
    for question in QUESTIONS:
        start = time.perf_counter()
        hits = searcher.search(question.text, mode).hits
        times.append((time.perf_counter() - start) * 1000)
        if question.answer is None:
            refused += not hits
            continue
        position = place(hits, question)
        places.append(position)
        pages_right += position > 0 and hits[position - 1].page == question.page
    found = sum(position > 0 for position in places)
    count = len(places)
    recall = sum(0 < position <= 5 for position in places) / count
    mrr = sum(1 / position for position in places if position) / count
    return (
        f"| {mode} | {recall:.0%} | {mrr:.2f} | {pages_right}/{found} "
        f"| {refused}/{len(QUESTIONS) - count} | {statistics.median(times):.0f} ms |"
    )


def evaluate(model: Model) -> None:
    embedder = OnnxEmbedder(model)
    embedder.embed_query("warm up")
    for long_pages in (False, True):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            searcher = Searcher(build(Path(folder), embedder, long_pages=long_pages), embedder)
            print(f"\n### {model.id}, {'long' if long_pages else 'short'} pages\n")
            print("| Search | Recall@5 | MRR | Right page | No-answer refused | Typical time |")
            print("|---|---|---|---|---|---|")
            for mode in (Mode.KEYWORD, Mode.MEANING, Mode.COMBINED):
                print(measure(searcher, mode))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--all-models", action="store_true")
    models = CANDIDATES if parser.parse_args().all_models else (DEFAULT_MODEL,)
    answerable = sum(question.answer is not None for question in QUESTIONS)
    print(f"{len(DOCUMENTS)} documents, {answerable} questions with an answer, ", end="")
    print(f"{len(QUESTIONS) - answerable} without.")
    for model in models:
        if not model.is_installed():
            raise SystemExit("Get the models first: uv run python scripts/get_model.py --all")
        evaluate(model)


if __name__ == "__main__":
    main()
