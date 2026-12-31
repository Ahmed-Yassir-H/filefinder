"""The whole path from adding a folder to finding words, through the server."""

import json
import os
import time
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from conftest import FakeEmbedder
from filefinder import watcher
from filefinder.answers import AnswerFailed, Cancellation, Cancelled, ModelState
from filefinder.app import create_app
from filefinder.reader_process import DirectReader
from filefinder.security import TOKEN_HEADER
from make_samples import write_samples

HOST = "127.0.0.1:8765"


class FakeModel:
    """A pretend AI model that repeats the first passage it is given."""

    def __init__(self) -> None:
        self.questions: list[str] = []
        self.failure: Exception | None = None

    def state(self) -> ModelState:
        return ModelState.NO_MODEL

    def chat(self, instructions: str, question: str, cancellation: Cancellation) -> str:
        self.questions.append(question)
        if self.failure:
            raise self.failure
        first = question.split("\n")[1]
        statement = {"passage": 1, "quote": first, "text": f"It says: {first}"}
        return json.dumps({"found": True, "statements": [statement]})


@pytest.fixture
def model() -> FakeModel:
    return FakeModel()


@pytest.fixture
def opened() -> list[Path]:
    return []


@pytest.fixture
def client(
    tmp_path: Path, data_dir: Path, opened: list[Path], model: FakeModel
) -> Iterator[TestClient]:
    static = tmp_path / "static"
    static.mkdir()
    app = create_app(
        token="t",
        host=HOST,
        static_dir=static,
        data_dir=data_dir,
        pick_folder=lambda: "/picked",
        embedder=FakeEmbedder(),
        launch=opened.append,
        reader=DirectReader(),
        chat_model=model,
    )
    with TestClient(app, base_url=f"http://{HOST}", headers={TOKEN_HEADER: "t"}) as test_client:
        yield test_client


def wait_until_idle(client: TestClient) -> None:
    deadline = time.monotonic() + 30
    while client.get("/api/progress").json()["stage"] != "idle":
        assert time.monotonic() < deadline, "indexing took too long"
        time.sleep(0.02)


def search(client: TestClient, text: str) -> list[dict[str, object]]:
    hits: list[dict[str, object]] = client.post("/api/search", json={"text": text}).json()["hits"]
    return hits


def test_add_search_update_and_remove(client: TestClient, docs: Path) -> None:
    write_samples(docs)
    assert client.post("/api/folders", json={"path": str(docs)}).status_code == 201
    wait_until_idle(client)

    (hit,) = search(client, "certificate")
    assert (hit["name"], hit["page"]) == ("1234.pdf", 2)
    (folder,) = client.get("/api/folders").json()
    assert folder["file_count"] == 14
    assert len(client.get("/api/problems").json()) == 7

    assert search(client, "vehicle cover")[0]["name"] == "1234.pdf"
    words_only = {"text": "vehicle cover", "mode": "keyword"}
    assert client.post("/api/search", json=words_only).json()["hits"] == []

    (docs / "new.txt").write_text("brandnew", encoding="utf-8")
    assert client.post("/api/scan").status_code == 202
    wait_until_idle(client)
    assert search(client, "brandnew")

    url = f"/api/folders/{folder['id']}"
    assert client.delete(url).status_code == 204
    assert client.delete(url).status_code == 404
    assert search(client, "certificate") == []
    assert (docs / "1234.pdf").is_file()


def test_refused_folder_has_a_clear_message(client: TestClient) -> None:
    response = client.post("/api/folders", json={"path": "relative"})
    assert response.status_code == 400
    assert response.json() == {"detail": "Enter the full path of a folder."}


def test_folder_picker(client: TestClient) -> None:
    assert client.post("/api/folders/pick").json() == {"path": "/picked"}


def test_very_long_search_is_refused(client: TestClient) -> None:
    assert client.post("/api/search", json={"text": "a" * 501}).status_code == 422


def add(client: TestClient, folder: Path) -> int:
    assert client.post("/api/folders", json={"path": str(folder)}).status_code == 201
    wait_until_idle(client)
    folders = client.get("/api/folders").json()
    return next(int(item["id"]) for item in folders if item["path"] == str(folder))


def set_day(path: Path, day: str) -> None:
    noon = datetime.fromisoformat(f"{day}T12:00").timestamp()
    os.utime(path, (noon, noon))


def test_filters(client: TestClient, docs: Path, tmp_path: Path) -> None:
    other = tmp_path.resolve() / "other"
    other.mkdir()
    for path, day in (
        (docs / "old.txt", "2020-05-10"),
        (docs / "new.MD", "2026-05-10"),
        (other / "other.txt", "2026-05-11"),
    ):
        path.write_text("same words", encoding="utf-8")
        set_day(path, day)
    docs_id, other_id = add(client, docs), add(client, other)

    def found(**filters: object) -> set[object]:
        query = {"text": "same words", **filters}
        response = client.post("/api/search", json=query)
        assert response.status_code == 200
        return {hit["name"] for hit in response.json()["hits"]}

    assert found() == {"old.txt", "new.MD", "other.txt"}
    assert found(extensions=[".md"]) == {"new.MD"}
    assert found(folder_id=other_id) == {"other.txt"}
    assert found(folder_id=docs_id, extensions=[".txt"]) == {"old.txt"}
    # Both ends of a date range are included.
    assert found(modified_from="2026-05-10", modified_to="2026-05-10") == {"new.MD"}
    assert found(modified_from="2026-05-11") == {"other.txt"}
    assert found(modified_to="2026-05-09") == {"old.txt"}
    assert found(modified_from="0001-01-01", modified_to="9999-12-31") == found()
    assert found(extensions=[".pdf"]) == set()
    assert found(folder_id=999) == set()


def test_filters_also_apply_to_meaning(client: TestClient, docs: Path) -> None:
    (docs / "a.txt").write_text("motor insurance", encoding="utf-8")
    (docs / "b.md").write_text("motor insurance", encoding="utf-8")
    add(client, docs)
    query = {"text": "vehicle cover", "mode": "meaning", "extensions": [".md"]}
    hits = client.post("/api/search", json=query).json()["hits"]
    assert [hit["name"] for hit in hits] == ["b.md"]


def test_open_file(client: TestClient, docs: Path, opened: list[Path]) -> None:
    file = docs / "a.txt"
    file.write_text("apple", encoding="utf-8")
    add(client, docs)
    (hit,) = search(client, "apple")
    url = f"/api/files/{hit['file_id']}/open"
    assert client.post(url).status_code == 204
    assert opened == [file]

    client.post("/api/pause")
    file.unlink()
    response = client.post(url)
    assert response.status_code == 409
    assert "moved or deleted" in response.json()["detail"]
    assert client.post("/api/files/999/open").status_code == 404
    assert opened == [file]


def test_theme_is_remembered(client: TestClient) -> None:
    assert client.get("/api/health").json()["theme"] == "system"
    assert client.put("/api/theme", json={"theme": "dark"}).status_code == 204
    assert client.get("/api/health").json()["theme"] == "dark"
    assert client.put("/api/theme", json={"theme": "pink"}).status_code == 422


def test_delete_all_data_keeps_the_users_files(
    client: TestClient, docs: Path, data_dir: Path
) -> None:
    file = docs / "a.txt"
    file.write_text("zanzibarsecret " * 50, encoding="utf-8")
    add(client, docs)
    client.put("/api/theme", json={"theme": "dark"})
    client.post("/api/pause")
    before = file.read_bytes(), file.stat().st_mtime_ns

    assert client.delete("/api/data").status_code == 204
    assert client.get("/api/folders").json() == []
    assert client.get("/api/health").json()["theme"] == "system"
    assert client.get("/api/progress").json()["paused"] is False
    assert search(client, "zanzibarsecret") == []
    for stored in data_dir.iterdir():
        content = stored.read_bytes().lower()
        assert b"zanzibarsecret" not in content
        assert b"a.txt" not in content
    assert (file.read_bytes(), file.stat().st_mtime_ns) == before

    add(client, docs)
    assert search(client, "zanzibarsecret")


def test_changes_are_picked_up_without_asking(
    client: TestClient, docs: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Shorter, to save time. The end-to-end tests use the real waiting time.
    monkeypatch.setattr(watcher, "QUIET_SECONDS", 0.3)
    add(client, docs)

    def eventually(text: str, names: list[str]) -> None:
        deadline = time.monotonic() + 20
        while (found := [hit["name"] for hit in search(client, text)]) != names:
            assert time.monotonic() < deadline, f"{text}: {found} instead of {names}"
            time.sleep(0.1)

    file = docs / "sub" / "a.txt"
    file.parent.mkdir()
    file.write_text("apple", encoding="utf-8")
    eventually("apple", ["a.txt"])
    file.write_text("banana instead", encoding="utf-8")
    eventually("banana", ["a.txt"])
    assert search(client, "apple") == []
    file = file.rename(docs / "b.txt")
    eventually("banana", ["b.txt"])
    file.unlink()
    eventually("banana", [])


def test_answers_are_off_until_turned_on(client: TestClient, docs: Path, model: FakeModel) -> None:
    (docs / "a.txt").write_text("motor insurance", encoding="utf-8")
    add(client, docs)
    question = {"text": "vehicle cover"}
    assert client.get("/api/answers").json() == {"enabled": False, "state": None}
    assert client.post("/api/answer", json=question).status_code == 409
    assert model.questions == []

    assert client.put("/api/answers", json={"enabled": True}).status_code == 204
    assert client.get("/api/answers").json() == {"enabled": True, "state": "no_model"}
    (statement,) = client.post("/api/answer", json=question).json()["statements"]
    assert statement["text"] == "It says: motor insurance"
    assert (statement["name"], statement["page"]) == ("a.txt", None)

    client.delete("/api/data")
    assert client.get("/api/answers").json()["enabled"] is False


def test_no_evidence_means_no_answer(client: TestClient, docs: Path, model: FakeModel) -> None:
    (docs / "a.txt").write_text("motor insurance", encoding="utf-8")
    add(client, docs)
    client.put("/api/answers", json={"enabled": True})
    for question in (
        {"text": "birth certificate"},
        {"text": "motor insurance", "extensions": [".pdf"]},
        # Only one of these words is in a file, which is too weak to prove anything.
        {"text": "motor unicorn", "mode": "keyword"},
    ):
        assert client.post("/api/answer", json=question).json() == {"statements": []}
    assert model.questions == []


def test_failed_and_stopped_answers_are_explained(
    client: TestClient, docs: Path, model: FakeModel
) -> None:
    (docs / "a.txt").write_text("motor insurance", encoding="utf-8")
    add(client, docs)
    client.put("/api/answers", json={"enabled": True})
    for failure, status in ((AnswerFailed("It broke."), 503), (Cancelled(), 409)):
        model.failure = failure
        assert client.post("/api/answer", json={"text": "motor"}).status_code == status
    assert client.delete("/api/answer").status_code == 204
