"""Runs the real app and asks the operating system what it does.

Other tests watch FileFinder's own Python code. This also covers the libraries
for models, PDFs and pictures, which are not written in Python.
"""

import ipaddress
import json
import os
import subprocess
import sys
import threading
import time
import urllib.request
from collections.abc import Iterator
from pathlib import Path

import psutil
import pytest

from make_samples import write_samples

ROOT = Path(__file__).resolve().parents[1]
# scripts/build_app.py sets this to test the program that people install.
BUILT = os.environ.get("FILEFINDER_PROGRAM")
PROGRAM = [BUILT] if BUILT else [sys.executable, "-m", "filefinder"]


class RunningApp:
    def __init__(self, data_dir: Path) -> None:
        self.process = subprocess.Popen(
            [*PROGRAM, "--no-window"],
            cwd=ROOT,
            env={**os.environ, "FILEFINDER_DATA_DIR": str(data_dir), "FILEFINDER_PORT": "0"},
            stdout=subprocess.PIPE,
            text=True,
        )
        assert self.process.stdout is not None
        address = self.process.stdout.readline().strip()
        self.base, self.token = address.split("/#token=")

    def call(self, method: str, path: str, body: object = None) -> object:
        request = urllib.request.Request(
            f"{self.base}/api/{path}",
            method=method,
            headers={"X-FileFinder-Token": self.token, "Content-Type": "application/json"},
            data=None if body is None else json.dumps(body).encode(),
        )
        with urllib.request.urlopen(request, timeout=60) as response:
            text = response.read()
        return json.loads(text) if text else None

    def wait_until_idle(self) -> None:
        deadline = time.monotonic() + 90
        while True:
            progress = self.call("GET", "progress")
            assert isinstance(progress, dict)
            if progress["stage"] == "idle":
                return
            assert time.monotonic() < deadline, "indexing took too long"
            time.sleep(0.1)

    def family(self) -> list[psutil.Process]:
        """The app and every process it started."""
        try:
            main = psutil.Process(self.process.pid)
            return [main, *main.children(recursive=True)]
        except psutil.NoSuchProcess:
            return []


@pytest.fixture
def app(tmp_path: Path) -> Iterator[RunningApp]:
    if not (ROOT / "frontend" / "dist" / "index.html").is_file():
        pytest.skip("the interface is not built")
    running = RunningApp(tmp_path / "data")
    yield running
    running.process.kill()
    running.process.wait(timeout=10)


def test_indexing_and_searching_only_talk_to_this_computer(app: RunningApp, docs: Path) -> None:
    write_samples(docs)
    outside: set[str] = set()
    local = 0
    finished = threading.Event()

    def watch() -> None:
        nonlocal local
        while not finished.is_set():
            for process in app.family():
                try:
                    connections = process.net_connections(kind="inet")
                except psutil.Error:
                    continue
                for connection in connections:
                    # "raddr" is the other side. A listening port only has our side.
                    for end in (connection.laddr, connection.raddr):
                        if not end:
                            continue
                        if ipaddress.ip_address(end.ip.split("%")[0]).is_loopback:
                            local += 1
                        else:
                            outside.add(f"{end.ip}:{end.port}")
            time.sleep(0.01)

    watcher = threading.Thread(target=watch)
    watcher.start()
    try:
        app.call("POST", "folders", {"path": str(docs)})
        app.wait_until_idle()
        for question in ("is my vehicle protected?", "bayaran elektrik", "HL-MOTOR-20391"):
            for mode in ("combined", "keyword", "meaning"):
                app.call("POST", "search", {"text": question, "mode": mode})
    finally:
        finished.set()
        watcher.join()
    assert local > 0, "the check itself did not see any connection"
    assert outside == set()


def test_no_helper_is_left_behind_after_a_crash(app: RunningApp, docs: Path) -> None:
    write_samples(docs)
    app.call("POST", "folders", {"path": str(docs)})
    app.wait_until_idle()
    family = app.family()
    assert len(family) > 1, "the helper that reads files is not running"
    # Killing gives the app no chance to tidy up.
    for process in family[:1]:
        process.kill()
    _, alive = psutil.wait_procs(family, timeout=15)
    assert alive == []


def test_every_feature_is_included(app: RunningApp, docs: Path) -> None:
    """A part that was left out of the installed program shows up here."""
    write_samples(docs)
    app.call("POST", "folders", {"path": str(docs)})
    app.wait_until_idle()

    def first(text: str, mode: str) -> tuple[object, object]:
        results = app.call("POST", "search", {"text": text, "mode": mode})
        assert isinstance(results, dict)
        return (results["hits"][0]["name"], results["hits"][0]["page"])

    assert first("HL-MOTOR-20391", "keyword") == ("1234.pdf", 2)
    assert first("is my vehicle protected?", "meaning") == ("1234.pdf", 2)
    assert first("bayaran elektrik", "keyword") == ("scan0007.docx", None)
    assert first("rabies vaccine", "keyword") == ("scan_0110.pdf", 2)
    assert first("cadar katil", "keyword") == ("IMG_2041.jpg", None)
    with urllib.request.urlopen(app.base, timeout=10) as page:
        assert b"FileFinder" in page.read()
