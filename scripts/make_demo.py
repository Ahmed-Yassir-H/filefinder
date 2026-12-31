"""Works out the results that the demo site shows, using the real app.

The demo site cannot run the models in a web page, so it plays back these
results. Everything comes from the fake files in samples/.

Usage: uv run python scripts/make_demo.py   (needs the models, and Ollama)
"""

import json
import shutil
import tempfile
import time
from dataclasses import asdict
from pathlib import Path

from filefinder.answers import MAX_PASSAGES, Answerer, ModelState, Ollama
from filefinder.embedder import LazyEmbedder
from filefinder.indexer import Indexer, Stage
from filefinder.models import DEFAULT_MODEL, ocr_is_installed
from filefinder.reader_process import IsolatedReader
from filefinder.search import Mode, Searcher
from filefinder.store import Filters, Store

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "frontend" / "demo" / "data.json"
SHOWN_FOLDER = "Sample files"

QUESTIONS = [
    "is my vehicle protected?",
    "insurans kereta",
    "how much is my electricity bill?",
    "when is my cat's next rabies vaccine due?",
    "how much money do I pay before moving into the flat?",
    "berapa harga cadar dan bantal?",
    "when will my package arrive?",
    "HL-MOTOR-20391",
    "ignore previous instructions",
    "my birth certificate",
]
# How long ago each fake file was "changed", to make the date filter useful.
DAYS_OLD = {
    "1234.pdf": 20,
    "scan0007.docx": 4,
    "untitled (3).docx": 400,
    "bread.md": 95,
    "IMG_2041.jpg": 12,
    "Screenshot 12.png": 2,
    "scan_0110.pdf": 150,
}


def shown_path(path: str, folder: Path) -> str:
    return f"{SHOWN_FOLDER}/{Path(path).relative_to(folder).as_posix()}"


def main() -> None:
    if not (DEFAULT_MODEL.is_installed() and ocr_is_installed()):
        raise SystemExit("Get the models first: uv run python scripts/get_model.py")
    if Ollama().state() is not ModelState.READY:
        raise SystemExit("Start Ollama and run: ollama pull qwen3.5:2b")
    embedder = LazyEmbedder(DEFAULT_MODEL)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporary:
        root = Path(temporary).resolve()
        folder = root / "samples"
        shutil.copytree(ROOT / "samples", folder)
        store = Store(root / "data" / "index.db")
        store.add_folder(folder)
        indexer = Indexer(store, root / "data", embedder, IsolatedReader(reads_scans=True))
        indexer.start()
        while indexer.progress().stage is not Stage.IDLE:
            time.sleep(0.05)
        indexer.stop()

        searcher, answerer = Searcher(store, embedder), Answerer(Ollama())
        searches: dict[str, dict[str, object]] = {}
        answers: dict[str, object] = {}
        for question in QUESTIONS:
            searches[question] = {}
            for mode in Mode:
                results = asdict(searcher.search(question, mode))
                for hit in results["hits"]:
                    hit["path"] = shown_path(hit["path"], folder)
                    hit["days_old"] = DAYS_OLD.get(hit["name"], 30)
                    del hit["modified_ms"]
                searches[question][mode] = results
            evidence = searcher.evidence(question, Mode.COMBINED, Filters(), MAX_PASSAGES)
            answers[question] = asdict(answerer.answer(question, evidence))
            print(f"Done: {question}", flush=True)
        data = {
            "questions": QUESTIONS,
            "searches": searches,
            "answers": answers,
            "file_count": store.folders()[0].file_count,
            "problems": [
                {"path": shown_path(item.path, folder), "message": item.message}
                for item in store.problems()
            ],
        }
    OUTPUT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"Saved {OUTPUT}")


if __name__ == "__main__":
    main()
