"""Reads documents in a separate process, so a harmful file cannot stop the app.

PDF, picture and text-recognition libraries are large programs written in C and
C++. A file made to break them could crash whatever process they run in. Here
that is a helper with one job, which can be stopped and started again.

This limits crashes and endless work. It is not a full security sandbox: the
helper runs with the same rights as the user.
"""

import json
import logging
import multiprocessing
import threading
import time
from collections.abc import Callable
from typing import Protocol

from filefinder.ocr import Ocr
from filefinder.readers import (
    MAX_SCAN_SECONDS,
    Document,
    Page,
    UnreadableDocument,
    read_document,
)

log = logging.getLogger(__name__)

# The reader has its own time limits. This one is for when those do not work.
GIVE_UP_SECONDS = MAX_SCAN_SECONDS + 120
LOOK_AGAIN_SECONDS = 0.5


class ReadingStopped(Exception):
    """The app is closing, so nothing was learned about the file."""


class Line(Protocol):
    """One end of the connection to the helper. Its real type depends on the system."""

    def send_bytes(self, data: bytes, /) -> None: ...

    def recv_bytes(self) -> bytes: ...

    def poll(self, seconds: float, /) -> bool: ...

    def close(self) -> None: ...


class Reader(Protocol):
    @property
    def reads_scans(self) -> bool: ...

    def read(self, extension: str, data: bytes) -> Document: ...

    def stop(self) -> None: ...


class DirectReader:
    """Reads in this process. Used by the helper itself, and by tests."""

    def __init__(self, ocr: Ocr | None = None) -> None:
        self._ocr = ocr

    @property
    def reads_scans(self) -> bool:
        return self._ocr is not None

    def read(self, extension: str, data: bytes) -> Document:
        return read_document(extension, data, self._ocr)

    def stop(self) -> None:
        pass


Worker = Callable[[Line, bool], None]


class IsolatedReader:
    def __init__(
        self,
        *,
        reads_scans: bool,
        worker: Worker | None = None,
        give_up_seconds: float = GIVE_UP_SECONDS,
    ) -> None:
        self.reads_scans = reads_scans
        self._worker = worker or _work
        self._give_up_seconds = give_up_seconds
        # A new, clean process. Copying this one could copy its locks half-used.
        self._context = multiprocessing.get_context("spawn")
        self._one_at_a_time = threading.Lock()
        self._process: multiprocessing.process.BaseProcess | None = None
        self._line: Line | None = None
        self._stopped = False

    def read(self, extension: str, data: bytes) -> Document:
        with self._one_at_a_time:
            try:
                line = self._helper()
                line.send_bytes(extension.encode())
                line.send_bytes(data)
                if not self._wait_for_reply(line):
                    self._end_helper()
                    raise UnreadableDocument("broken", "This file took too long to read.")
                # Plain JSON, because unpacking Python objects sent by a helper that
                # a harmful file has taken over could run code in this process.
                reply = json.loads(line.recv_bytes())
            except (EOFError, OSError, ValueError) as error:
                self._end_helper()
                if self._stopped:
                    raise ReadingStopped from error
                log.warning("The helper that reads files stopped and will be started again.")
                raise UnreadableDocument(
                    "broken", "This file made the reader stop, so it was skipped."
                ) from error
        if "error" in reply:
            raise UnreadableDocument(reply["status"], reply["error"])
        pages = [Page(number, text) for number, text in reply["pages"]]
        return Document(pages, reply["status"], reply["message"])

    def stop(self) -> None:
        self._stopped = True
        # Not waiting for the lock: this is how reading in progress is interrupted.
        process = self._process
        # Without a number it has not started yet, and will not be used once it has.
        if process is not None and process.pid is not None:
            process.kill()

    def _wait_for_reply(self, line: Line) -> bool:
        """False if it takes too long. An error if the helper is gone."""
        deadline = time.monotonic() + self._give_up_seconds
        while not line.poll(LOOK_AGAIN_SECONDS):
            # Usually the connection itself reports this. It does not if the helper
            # ends while it is still starting, so also look at the process.
            gone = self._process is None or not self._process.is_alive()
            if self._stopped or (gone and not line.poll(0)):
                raise EOFError
            if time.monotonic() > deadline:
                return False
        return True

    def _helper(self) -> Line:
        if self._stopped:
            raise ReadingStopped
        if self._line is None or self._process is None or not self._process.is_alive():
            self._end_helper()
            ours, theirs = self._context.Pipe()
            self._line = ours
            self._process = self._context.Process(
                target=self._worker, args=(theirs, self.reads_scans), daemon=True
            )
            self._process.start()
            # Only the helper holds this end now, so we notice when it is gone.
            theirs.close()
        return self._line

    def _end_helper(self) -> None:
        if self._process is not None:
            if self._process.pid is not None:
                self._process.kill()
                self._process.join(timeout=5)
            self._process = None
        if self._line is not None:
            self._line.close()
            self._line = None


def _work(line: Line, reads_scans: bool) -> None:
    """The helper: receive a file, send back its text, repeat until the app is gone."""
    ocr: Ocr | None = None
    if reads_scans:
        from filefinder.models import OCR_DIR
        from filefinder.ocr import TesseractOcr

        ocr = TesseractOcr(OCR_DIR)
    reader = DirectReader(ocr)
    while True:
        try:
            extension = line.recv_bytes().decode()
            data = line.recv_bytes()
        except (EOFError, OSError):
            return
        reply: dict[str, object]
        try:
            document = reader.read(extension, data)
            reply = {
                "status": document.status,
                "message": document.message,
                "pages": [(page.number, page.text) for page in document.pages],
            }
        except UnreadableDocument as error:
            reply = {"status": error.status, "error": str(error)}
        except Exception:
            reply = {"status": "broken", "error": "This file could not be read."}
        line.send_bytes(json.dumps(reply).encode())
