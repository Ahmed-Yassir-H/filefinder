"""Starts FileFinder: a local server plus a desktop window."""

import argparse
import html
import multiprocessing
import os
import socket
import sys
import threading
import time

import uvicorn

from filefinder.answers import Ollama
from filefinder.app import create_app
from filefinder.embedder import LazyEmbedder
from filefinder.models import DEFAULT_MODEL, ocr_is_installed
from filefinder.opener import open_with_default_program
from filefinder.paths import data_dir
from filefinder.reader_process import IsolatedReader
from filefinder.resources import INTERFACE_DIR, is_installed_app
from filefinder.security import new_token

LOCALHOST = "127.0.0.1"
START_TIMEOUT_SECONDS = 15


def chosen_port() -> int:
    """Read FILEFINDER_PORT. 0 means "any free port"."""
    raw = os.environ.get("FILEFINDER_PORT", "0")
    if not raw.isdecimal() or int(raw) > 65535:
        raise SystemExit("FILEFINDER_PORT must be a number from 0 to 65535.")
    return int(raw)


def open_socket(port: int) -> socket.socket:
    """Reserve a port on this computer only."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind((LOCALHOST, port))
        # Listen now, so early requests wait for the server instead of failing.
        sock.listen()
    except OSError as error:
        sock.close()
        raise SystemExit(f"Port {port} is not available: {error.strerror}") from error
    return sock


def wait_until_started(server: uvicorn.Server, thread: threading.Thread) -> None:
    deadline = time.monotonic() + START_TIMEOUT_SECONDS
    while not server.started:
        if not thread.is_alive() or time.monotonic() > deadline:
            raise SystemExit("FileFinder's local server did not start.")
        time.sleep(0.02)


def choose_folder() -> str | None:
    """Show the computer's own folder picker."""
    import webview

    chosen = webview.windows[0].create_file_dialog(webview.FileDialog.FOLDER)
    return str(chosen[0]) if chosen else None


def show_problem(message: str) -> None:
    """An installed app has no terminal, so explain the problem in a window."""
    import webview

    page = f"""<body style="font: 16px system-ui, sans-serif; margin: 2rem">
        <h1 style="font-size: 1.25rem">FileFinder could not start</h1>
        <p>{html.escape(message)}</p></body>"""
    webview.create_window("FileFinder", html=page, width=520, height=260)
    webview.start()


def main() -> None:
    # Lets the helper process start from the installed program.
    multiprocessing.freeze_support()
    try:
        run()
    except (RuntimeError, SystemExit, OSError) as error:
        if not is_installed_app() or not str(error) or isinstance(getattr(error, "code", ""), int):
            raise
        show_problem(str(error))


def run() -> None:
    parser = argparse.ArgumentParser(prog="filefinder")
    parser.add_argument(
        "--no-window",
        action="store_true",
        help="print the private address instead of opening a window (for development)",
    )
    args = parser.parse_args()

    if not (INTERFACE_DIR / "index.html").is_file():
        raise SystemExit("The interface is not built yet. Run: npm --prefix frontend run build")

    sock = open_socket(chosen_port())
    host = f"{LOCALHOST}:{sock.getsockname()[1]}"
    token = new_token()
    app = create_app(
        token=token,
        host=host,
        static_dir=INTERFACE_DIR,
        data_dir=data_dir(),
        pick_folder=None if args.no_window else choose_folder,
        launch=open_with_default_program,
        reader=IsolatedReader(reads_scans=ocr_is_installed()),
        chat_model=Ollama(),
        embedder=LazyEmbedder(DEFAULT_MODEL) if DEFAULT_MODEL.is_installed() else None,
    )
    server = uvicorn.Server(uvicorn.Config(app, log_config=None, access_log=False))

    # The part after "#" is never sent over the network or written to logs.
    address = f"http://{host}/#token={token}"

    if args.no_window:
        sys.stdout.write(f"{address}\n")
        sys.stdout.flush()
        server.run(sockets=[sock])
        return

    import webview

    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    try:
        wait_until_started(server, thread)
        webview.create_window("FileFinder", address, width=1100, height=760, min_size=(480, 480))
        webview.start()
    finally:
        server.should_exit = True
        thread.join(timeout=5)


if __name__ == "__main__":
    main()
