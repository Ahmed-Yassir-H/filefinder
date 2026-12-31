"""The final quality test: real files, the whole app, and unseen questions.

Unlike evaluate.py, this writes real PDF, Word, text and picture files with bad
names, then reads them exactly as the app does, including text recognition.

Usage: uv run python evaluation/final_test.py [--answers]
"""

import argparse
import random
import re
import statistics
import sys
import tempfile
import textwrap
import time
from collections import defaultdict
from pathlib import Path

from filefinder.answers import MAX_PASSAGES, Answerer, ModelState, Ollama
from filefinder.embedder import LazyEmbedder
from filefinder.indexer import Indexer, Meaning, Stage
from filefinder.models import DEFAULT_MODEL, ocr_is_installed
from filefinder.reader_process import IsolatedReader
from filefinder.search import Hit, Mode, Searcher
from filefinder.store import Filters, Store

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from final_set import DOCUMENTS, QUESTIONS, Question
from make_samples import pdf, pdf_of_pictures, picture, picture_file, word

LINE_LENGTH = 78
PICTURE_LINE_LENGTH = 44
SAMPLES_FOR_RANGE = 2000


def lines(text: str, length: int) -> list[str]:
    return [part for line in text.split("\n") for part in textwrap.wrap(line, length)]


def file_bytes(name: str, pages: list[str]) -> bytes:
    kind = Path(name).suffix
    if kind == ".pdf" and name.startswith("scan"):
        return pdf_of_pictures(*(picture(lines(page, PICTURE_LINE_LENGTH)) for page in pages))
    if kind == ".pdf":
        return pdf(*(lines(page, LINE_LENGTH) for page in pages))
    if kind == ".docx":
        return word([line for page in pages for line in page.split("\n")])
    if kind in (".jpg", ".png"):
        image = picture(lines(pages[0], PICTURE_LINE_LENGTH), tilt=1)
        return picture_file(image, "JPEG" if kind == ".jpg" else "PNG")
    return "\n".join(pages).encode()


def index_files(root: Path, embedder: LazyEmbedder) -> Store:
    folder = root / "files"
    folder.mkdir()
    for name, pages in DOCUMENTS.items():
        (folder / name).write_bytes(file_bytes(name, pages))
    store = Store(root / "data" / "index.db")
    store.add_folder(folder)
    indexer = Indexer(store, root / "data", embedder, IsolatedReader(reads_scans=True))
    start = time.perf_counter()
    indexer.start()
    while indexer.progress().stage is not Stage.IDLE:
        time.sleep(0.05)
    seconds = time.perf_counter() - start
    working = indexer.progress().meaning is Meaning.READY
    indexer.stop()
    if store.problems() or not working:
        raise SystemExit(f"Some files were not read: {store.problems()}")
    print(f"{len(DOCUMENTS)} files read and understood in {seconds:.0f} s")
    return store


def place(hits: list[Hit], question: Question) -> int:
    """Position of the right file, counting from 1. 0 means it is missing."""
    return next((i for i, hit in enumerate(hits, start=1) if hit.name == question.answer), 0)


def scores(places: list[int]) -> tuple[float, float, float]:
    count = len(places)
    first = sum(position == 1 for position in places) / count
    recall = sum(0 < position <= 5 for position in places) / count
    return first, recall, sum(1 / position for position in places if position) / count


def likely_range(places: list[int]) -> str:
    """How much Recall@5 could differ with other questions like these (bootstrap)."""
    rng = random.Random(1)  # noqa: S311
    results = sorted(
        scores(rng.choices(places, k=len(places)))[1] for _ in range(SAMPLES_FOR_RANGE)
    )
    low, high = results[int(SAMPLES_FOR_RANGE * 0.025)], results[int(SAMPLES_FOR_RANGE * 0.975)]
    return f"{low:.0%} to {high:.0%}"


def test_search(searcher: Searcher) -> None:
    searcher.search("warm up")
    missed: list[str] = []
    print("\n| Search | Right file first | Recall@5 | Likely range | MRR ", end="")
    print(
        "| Right page | No-answer refused | Typical | Slow |\n|---|---|---|---|---|---|---|---|---|"
    )
    kinds: dict[str, dict[str, list[int]]] = defaultdict(dict)
    for mode in (Mode.KEYWORD, Mode.MEANING, Mode.COMBINED):
        places: list[int] = []
        by_kind: dict[str, list[int]] = defaultdict(list)
        with_page = right_page = refused = 0
        times: list[float] = []
        for question in QUESTIONS:
            start = time.perf_counter()
            hits = searcher.search(question.text, mode).hits
            times.append((time.perf_counter() - start) * 1000)
            if question.answer is None:
                refused += not hits
                if hits and mode is Mode.COMBINED:
                    missed.append(f"wrongly suggested {hits[0].name!r} for: {question.text}")
                continue
            position = place(hits, question)
            places.append(position)
            by_kind[question.kind].append(position)
            if position and question.page:
                with_page += 1
                right_page += hits[position - 1].page == question.page
            if mode is Mode.COMBINED and not 0 < position <= 5:
                missed.append(f"place {position or 'none'}: {question.text} -> {question.answer}")
        first, recall, mrr = scores(places)
        slow = sorted(times)[int(len(times) * 0.95)]
        print(
            f"| {mode} | {first:.0%} | {recall:.0%} | {likely_range(places)} | {mrr:.2f} "
            f"| {right_page}/{with_page} | {refused}/{len(QUESTIONS) - len(places)} "
            f"| {statistics.median(times):.0f} ms | {slow:.0f} ms |"
        )
        for kind, values in by_kind.items():
            kinds[kind][mode] = values
    print("\n| Kind of question | Count | Keyword | Meaning | Combined |\n|---|---|---|---|---|")
    for kind, modes in kinds.items():
        cells = " | ".join(f"{scores(modes[mode])[1]:.0%}" for mode in modes)
        print(f"| {kind} | {len(modes[Mode.COMBINED])} | {cells} |")
    print("\nCombined search did not manage these:")
    for item in missed:
        print(f"- {item}")


def plain(text: str) -> str:
    return re.sub(r"[\s,]", "", text).casefold()


def test_answers(searcher: Searcher) -> None:
    if Ollama().state() is not ModelState.READY:
        raise SystemExit("Start Ollama and run: ollama pull qwen3.5:2b")
    answerer = Answerer(Ollama())
    counts: dict[str, int] = defaultdict(int)
    times: list[float] = []
    print("\nAI answers:")
    for question in QUESTIONS:
        if question.answer is not None and not question.fact:
            continue
        evidence = searcher.evidence(question.text, Mode.COMBINED, Filters(), MAX_PASSAGES)
        start = time.perf_counter()
        statements = answerer.answer(question.text, evidence).statements
        if evidence:
            times.append(time.perf_counter() - start)
        if question.answer is None:
            verdict = "wrongly answered" if statements else "correctly refused"
        elif not statements:
            verdict = "no answer"
        else:
            proved = any(
                item.name == question.answer and plain(question.fact) in plain(item.text)
                for item in statements
            )
            verdict = "right" if proved else "wrong"
        counts[verdict] += 1
        said = "; ".join(f"{item.text} [{item.name}]" for item in statements)
        print(f"- {verdict}: {question.text} {said}", flush=True)
    print(f"\n{dict(counts)}")
    print(f"Typical time {statistics.median(times):.0f} s, longest {max(times):.0f} s")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--answers", action="store_true", help="also test AI answers (slow)")
    options = parser.parse_args()
    if not (DEFAULT_MODEL.is_installed() and ocr_is_installed()):
        raise SystemExit("Get the models first: uv run python scripts/get_model.py")
    answerable = sum(question.answer is not None for question in QUESTIONS)
    print(f"{len(DOCUMENTS)} documents, {answerable} questions with an answer, ", end="")
    print(f"{len(QUESTIONS) - answerable} without.")
    embedder = LazyEmbedder(DEFAULT_MODEL)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        searcher = Searcher(index_files(Path(folder).resolve(), embedder), embedder)
        test_search(searcher)
        if options.answers:
            test_answers(searcher)


if __name__ == "__main__":
    main()
