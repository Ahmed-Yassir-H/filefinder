"""Turns the bytes of a document into plain text, page by page.

Readers only ever receive bytes, so nothing here can change a file. The text is
treated purely as data: it is never run, and never followed as instructions.
"""

import io
import re
import threading
import time
import unicodedata
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass

import docx
import pypdfium2
from docx.document import Document as DocxDocument
from docx.table import Table, _Cell
from PIL import Image

from filefinder.ocr import LONGEST_SIDE, Ocr, PictureTooLarge, open_picture

SUPPORTED_EXTENSIONS = frozenset({".pdf", ".docx", ".txt", ".md", ".jpg", ".jpeg", ".png"})
PICTURE_EXTENSIONS = frozenset({".jpg", ".jpeg", ".png"})

MAX_FILE_BYTES = 100 * 1024 * 1024
MAX_PAGES = 3000
MAX_TEXT_CHARS = 10_000_000
MAX_UNZIPPED_BYTES = 300 * 1024 * 1024
MAX_SECONDS = 120
# Reading scans is much slower than reading text.
MAX_SCAN_SECONDS = 600
SCAN_DPI = 300
MAX_TABLE_DEPTH = 5

# The PDF library must not be used by two threads at once.
_pdf_lock = threading.Lock()

# PDFs mark a word split across two lines with one of these characters.
_SPLIT_WORD = re.compile("[\ufffe\x02\xad](?:\r?\n)?")
_CONTROL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


class UnreadableDocument(Exception):
    """The file cannot be read. `status` is a code, the message is for people."""

    def __init__(self, status: str, message: str) -> None:
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class Page:
    number: int | None  # None when the format has no fixed pages
    text: str


@dataclass(frozen=True)
class Document:
    pages: list[Page]
    status: str = "ok"
    message: str = ""


def clean(text: str) -> str:
    """Tidy text so that words match no matter how a file encoded them."""
    text = _SPLIT_WORD.sub("", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return _CONTROL.sub("", unicodedata.normalize("NFKC", text)).strip()


def read_document(extension: str, data: bytes, ocr: Ocr | None = None) -> Document:
    """Read a file. Without `ocr`, scans and photos get the status "scan"."""
    if len(data) > MAX_FILE_BYTES:
        raise UnreadableDocument("too_large", "This file is too large to read.")
    if not data:
        return Document([], "empty", "This file is empty.")
    if extension == ".pdf":
        document = _read_pdf(data, ocr)
    elif extension == ".docx":
        document = _read_docx(data)
    elif extension in (".txt", ".md"):
        document = _limited([Page(None, clean(_decode(data)))])
    elif extension in PICTURE_EXTENSIONS:
        document = _read_picture(data, ocr)
    else:
        raise ValueError(f"Unsupported file type: {extension}")
    if document.status == "ok" and not any(page.text for page in document.pages):
        if extension == ".pdf" or extension in PICTURE_EXTENSIONS:
            if ocr is None:
                message = "This is a picture of text. The files for reading scans are missing."
                return Document([], "scan", message)
            return Document([], "no_text", "No readable text was found in this picture or scan.")
        return Document([], "empty", "This file has no text.")
    return document


def _limited(pages: list[Page]) -> Document:
    kept: list[Page] = []
    remaining = MAX_TEXT_CHARS
    for page in pages:
        if len(page.text) > remaining:
            kept.append(Page(page.number, page.text[:remaining]))
            return Document(kept, "partial", "Only the first part of this very long file was read.")
        kept.append(page)
        remaining -= len(page.text)
    return Document(kept)


def _decode(data: bytes) -> str:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", errors="replace")
    if b"\x00" in data:
        raise UnreadableDocument("broken", "This does not look like a text file.")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        # Older Windows programs often saved text this way.
        return data.decode("cp1252", errors="replace")


def _read_picture(data: bytes, ocr: Ocr | None) -> Document:
    try:
        image = open_picture(data)
    except PictureTooLarge as error:
        raise UnreadableDocument("too_large", "This picture is too large to read.") from error
    except Exception as error:
        # A damaged picture can fail in many different ways inside the library.
        raise UnreadableDocument("broken", "This picture is damaged.") from error
    if ocr is None:
        return Document([])
    return _limited([Page(None, clean(ocr.read(image)))])


def _read_pdf(data: bytes, ocr: Ocr | None) -> Document:
    with _pdf_lock:
        try:
            pdf = pypdfium2.PdfDocument(data)
        except pypdfium2.PdfiumError as error:
            if error.err_code in (
                pypdfium2.raw.FPDF_ERR_PASSWORD,
                pypdfium2.raw.FPDF_ERR_SECURITY,
            ):
                raise UnreadableDocument(
                    "protected", "This PDF is protected with a password."
                ) from error
            raise UnreadableDocument("broken", "This PDF is damaged.") from error
        try:
            return _read_pdf_pages(pdf, ocr)
        finally:
            pdf.close()


def _read_pdf_pages(pdf: pypdfium2.PdfDocument, ocr: Ocr | None) -> Document:
    start = time.monotonic()
    limit = MAX_SECONDS
    count = len(pdf)
    pages: list[Page] = []
    failed = 0
    total = 0
    for index in range(min(count, MAX_PAGES)):
        if time.monotonic() - start > limit or total > MAX_TEXT_CHARS:
            break
        try:
            page = pdf[index]
            try:
                text_page = page.get_textpage()
                try:
                    text = clean(text_page.get_text_bounded())
                finally:
                    text_page.close()
                if not text and ocr is not None and _has_content(page):
                    limit = MAX_SCAN_SECONDS
                    text = clean(ocr.read(_page_picture(page)))
            finally:
                page.close()
        except pypdfium2.PdfiumError:
            failed += 1
            text = ""
        total += len(text)
        pages.append(Page(index + 1, text))
    if failed and failed == len(pages):
        raise UnreadableDocument("broken", "This PDF is damaged.")
    if len(pages) < count:
        message = f"Only the first {len(pages)} of {count} pages were read."
        return Document(pages, "partial", message)
    if failed:
        return Document(pages, "partial", f"{failed} of {count} pages could not be read.")
    return _limited(pages)


def _has_content(page: pypdfium2.PdfPage) -> bool:
    """False for a blank page, which would only waste time."""
    return next(iter(page.get_objects(max_depth=1)), None) is not None


def _page_picture(page: pypdfium2.PdfPage) -> Image.Image:
    # A page can claim to be any size, so limit how large its picture gets.
    scale = min(SCAN_DPI / 72, LONGEST_SIDE / max(*page.get_size(), 1))
    picture: Image.Image = page.render(scale=scale, grayscale=True).to_pil()
    return picture


def _read_docx(data: bytes) -> Document:
    if data.startswith(b"\xd0\xcf\x11\xe0"):
        raise UnreadableDocument(
            "protected", "This document has a password, or uses an old Word format."
        )
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            unzipped = sum(entry.file_size for entry in archive.infolist())
        if unzipped > MAX_UNZIPPED_BYTES:
            raise UnreadableDocument("too_large", "This document is too large when unpacked.")
        text = "\n".join(_docx_text(docx.Document(io.BytesIO(data))))
    except UnreadableDocument:
        raise
    except Exception as error:
        # A damaged document can fail in many different ways inside the library.
        raise UnreadableDocument("broken", "This Word document is damaged.") from error
    # Word decides page breaks when it displays a file, so there is no page number.
    return _limited([Page(None, clean(text))])


def _docx_text(container: DocxDocument | _Cell, depth: int = 0) -> Iterator[str]:
    for block in container.iter_inner_content():
        if not isinstance(block, Table):
            yield block.text
        elif depth < MAX_TABLE_DEPTH:
            for row in block.rows:
                cells: list[str] = []
                previous = None
                for cell in row.cells:
                    # Merged cells appear once for every column they cover.
                    if cell._tc is not previous:
                        cells.append("\n".join(_docx_text(cell, depth + 1)))
                    previous = cell._tc
                yield " | ".join(cells)
