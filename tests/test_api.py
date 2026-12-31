"""The whole path from adding a folder to finding words, through the server."""

import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from conftest import FakeEmbedder
from filefinder.app import create_app
from filefinder.security import TOKEN_HEADER
from make_samples import write_samples

HOST = "127.0.0.1:8765"


@pytest.fixture
def client(tmp_path: Path, data_dir: Path) -> Iterator[TestClient]:
    static = tmp_path / "static"
    static.mkdir()
    app = create_app(
        token="t",
        host=HOST,
        static_dir=static,
        data_dir=data_dir,
        pick_folder=lambda: "/picked",
        embedder=FakeEmbedder(),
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
    assert folder["file_count"] == 11
    assert len(client.get("/api/problems").json()) == 4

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
