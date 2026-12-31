"""Only FileFinder's own window may use the local server."""

import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from filefinder import __version__
from filefinder.answers import Ollama
from filefinder.app import create_app
from filefinder.reader_process import DirectReader
from filefinder.security import TOKEN_HEADER, new_token

HOST = "127.0.0.1:8765"
TOKEN = "test-token"


def make_app(folder: Path) -> FastAPI:
    return create_app(
        token=TOKEN,
        host=HOST,
        static_dir=folder,
        data_dir=folder / "data",
        pick_folder=None,
        embedder=None,
        launch=lambda _: None,
        reader=DirectReader(),
        chat_model=Ollama(),
    )


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    (tmp_path / "index.html").write_text("<h1>FileFinder</h1>", encoding="utf-8")
    app = make_app(tmp_path)
    with TestClient(app, base_url=f"http://{HOST}") as test_client:
        yield test_client


def test_correct_token_is_accepted(client: TestClient) -> None:
    response = client.get("/api/health", headers={TOKEN_HEADER: TOKEN})
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "version": __version__,
        "can_browse": False,
        "theme": "system",
        "index_was_reset": False,
    }


@pytest.mark.parametrize("token", [None, "", "wrong", TOKEN + "x"])
def test_missing_or_wrong_token_is_rejected(client: TestClient, token: str | None) -> None:
    headers = {} if token is None else {TOKEN_HEADER: token}
    assert client.get("/api/health", headers=headers).status_code == 401


@pytest.mark.parametrize("path", ["/api", "/api/", "/api/unknown", "/api//health"])
def test_every_api_path_needs_the_token(client: TestClient, path: str) -> None:
    assert client.get(path).status_code == 401


@pytest.mark.parametrize(
    "origin", ["https://evil.example", "http://localhost:8765", "http://127.0.0.1:9999", "null"]
)
def test_other_websites_are_rejected_even_with_the_token(client: TestClient, origin: str) -> None:
    response = client.get("/api/health", headers={TOKEN_HEADER: TOKEN, "Origin": origin})
    assert response.status_code == 403
    assert "access-control-allow-origin" not in response.headers


def test_own_origin_is_accepted(client: TestClient) -> None:
    headers = {TOKEN_HEADER: TOKEN, "Origin": f"http://{HOST}"}
    assert client.get("/api/health", headers=headers).status_code == 200


@pytest.mark.parametrize("host", ["evil.example", "evil.example:8765", "localhost:8765"])
@pytest.mark.parametrize("path", ["/", "/api/health"])
def test_unexpected_host_is_rejected(client: TestClient, host: str, path: str) -> None:
    response = client.get(path, headers={TOKEN_HEADER: TOKEN, "Host": host})
    assert response.status_code == 403


def test_websockets_are_refused(client: TestClient) -> None:
    with pytest.raises(WebSocketDisconnect), client.websocket_connect("/api/health"):
        pass


def test_page_has_security_headers_and_no_secret(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert "default-src 'none'" in response.headers["content-security-policy"]
    assert response.headers["x-frame-options"] == "DENY"
    assert TOKEN not in response.text


def test_rejections_also_have_security_headers(client: TestClient) -> None:
    assert client.get("/api/health").headers["x-content-type-options"] == "nosniff"


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_online_docs_pages_are_off(client: TestClient, path: str) -> None:
    assert client.get(path).status_code == 404


def test_files_outside_the_interface_folder_are_not_served(
    client: TestClient, tmp_path: Path
) -> None:
    secret = tmp_path.parent / "outside.txt"
    secret.write_text("private", encoding="utf-8")
    for path in ("/../outside.txt", "/%2e%2e/outside.txt", "/..%5coutside.txt"):
        response = client.get(path)
        assert response.status_code == 404
        assert "private" not in response.text


def test_usage_data_stays_off_even_if_the_environment_asks_for_it(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("FASTAPI_OTEL_AUTO_CONFIGURE", "true")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://127.0.0.1:9")
    app = make_app(tmp_path)
    assert not app._native_telemetry.enabled()
    assert app._telemetry["auto_configure"] is False


def test_tokens_are_long_and_different() -> None:
    first, second = new_token(), new_token()
    assert first != second
    assert len(first) >= 43


def test_usage_reports_are_off_before_the_model_library_loads() -> None:
    """The library may report its own start, so switching it off afterwards is too late."""
    script = """
import os, sys
class Watcher:
    def find_spec(self, name, path=None, target=None):
        if name == "onnxruntime":
            print("reports off:", os.environ.get("ORT_DISABLE_TELEMETRY"))
            sys.exit()
sys.meta_path.insert(0, Watcher())
from filefinder.embedder import OnnxEmbedder
from filefinder.models import DEFAULT_MODEL
OnnxEmbedder(DEFAULT_MODEL)
"""
    environment = {k: v for k, v in os.environ.items() if k != "ORT_DISABLE_TELEMETRY"}
    result = subprocess.run(
        [sys.executable, "-c", script], env=environment, capture_output=True, text=True, timeout=60
    )
    assert result.stdout.strip() == "reports off: 1", result.stderr
