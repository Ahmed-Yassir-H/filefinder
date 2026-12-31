"""Reading scans and photos, with a pretend engine and with the real one."""

import io
import os
from pathlib import Path

import pytest
from PIL import Image
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

from filefinder import ocr as ocr_module
from filefinder import readers
from filefinder.models import OCR_DIR, ocr_is_installed
from filefinder.ocr import TesseractOcr, prepare
from filefinder.reader_process import DirectReader
from filefinder.readers import Page, UnreadableDocument, read_document
from filefinder.scanner import scan_folder
from filefinder.search import Searcher
from filefinder.store import Store
from make_samples import (
    pdf_of_pictures,
    picture,
    picture_file,
    samples,
    scanned_pdf,
    write_samples,
)


class FakeOcr:
    def __init__(self, *texts: str) -> None:
        self.texts = list(texts)
        self.seen: list[Image.Image] = []

    def read(self, image: Image.Image) -> str:
        self.seen.append(image)
        return self.texts.pop(0)


def names(store: Store, query: str) -> list[str]:
    return [hit.name for hit in Searcher(store, None).search(query).hits]


@pytest.mark.parametrize(
    ("extension", "kind"), [(".jpg", "JPEG"), (".jpeg", "JPEG"), (".png", "PNG")]
)
def test_picture_text_has_no_page(extension: str, kind: str) -> None:
    data = picture_file(picture(["Hello"]), kind)
    assert read_document(extension, data, FakeOcr("Hello")).pages == [Page(None, "Hello")]


def test_only_pages_without_text_are_scanned() -> None:
    buffer = io.BytesIO()
    canvas = Canvas(buffer)
    canvas.drawString(72, 700, "Typed page")
    canvas.showPage()
    canvas.showPage()  # blank
    canvas.drawImage(ImageReader(picture(["Scanned"])), 20, 400, 500, 150)
    canvas.save()
    data = buffer.getvalue()
    engine = FakeOcr("Scanned page")
    document = read_document(".pdf", data, engine)
    assert document.pages == [Page(1, "Typed page"), Page(2, ""), Page(3, "Scanned page")]
    # The blank second page is not worth the time.
    assert len(engine.seen) == 1


def test_without_the_language_files_scans_are_listed() -> None:
    for extension, data in ((".pdf", scanned_pdf()), (".png", samples()["Screenshot 12.png"])):
        assert read_document(extension, data).status == "scan"


def test_scan_without_readable_text() -> None:
    document = read_document(".pdf", scanned_pdf(), FakeOcr(""))
    assert (document.pages, document.status) == ([], "no_text")


@pytest.mark.parametrize(
    "data",
    [b"not a picture", samples()["IMG_2041.jpg"][:3000], samples()["Screenshot 12.png"][:300]],
)
def test_damaged_pictures(data: bytes) -> None:
    with pytest.raises(UnreadableDocument, match="damaged"):
        read_document(".jpg", data, FakeOcr("x"))


def test_other_formats_with_a_picture_name_are_refused() -> None:
    buffer = io.BytesIO()
    picture(["Hello"]).save(buffer, "TIFF")
    with pytest.raises(UnreadableDocument, match="damaged"):
        read_document(".png", buffer.getvalue(), FakeOcr("x"))


def test_huge_picture_is_refused_before_it_is_unpacked(monkeypatch: pytest.MonkeyPatch) -> None:
    data = samples()["Screenshot 12.png"]
    monkeypatch.setattr(ocr_module, "MAX_PIXELS", 1000)
    monkeypatch.setattr(Image.Image, "load", lambda _: pytest.fail("unpacked"))
    with pytest.raises(UnreadableDocument) as caught:
        read_document(".png", data, FakeOcr("x"))
    assert caught.value.status == "too_large"


def test_sideways_phone_photo_is_turned() -> None:
    image = Image.new("L", (300, 100), 255)
    exif = Image.Exif()
    exif[0x0112] = 6  # "turn me clockwise"
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", exif=exif)
    engine = FakeOcr("x")
    read_document(".jpg", buffer.getvalue(), engine)
    assert engine.seen[0].size == (100, 300)


def test_prepare_uses_a_white_background_and_sensible_sizes() -> None:
    clear = Image.new("RGBA", (100, 50), (0, 0, 0, 0))
    ready = prepare(clear)
    assert (ready.mode, ready.size, ready.getpixel((0, 0))) == ("L", (200, 100), 255)
    assert max(prepare(Image.new("RGB", (9000, 3000))).size) == ocr_module.LONGEST_SIDE


def test_long_scan_is_partly_read_and_says_so(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(readers, "MAX_SCAN_SECONDS", -1)
    data = pdf_of_pictures(picture(["one"]), picture(["two"]))
    document = read_document(".pdf", data, FakeOcr("one", "two"))
    assert document.status == "partial"
    assert document.message == "Only the first 1 of 2 pages were read."


def test_scans_are_read_once_the_language_files_arrive(
    store: Store, docs: Path, data_dir: Path
) -> None:
    (docs / "a.png").write_bytes(picture_file(picture(["Hello"]), "PNG"))
    store.add_folder(docs)
    folder = store.folders()[0]
    scan_folder(store, folder, data_dir)
    assert store.problems()[0].status == "scan"

    scan_folder(store, folder, data_dir, reader=DirectReader(FakeOcr("Hello")))
    assert store.problems() == []
    assert names(store, "hello") == ["a.png"]
    # Already read, so the engine is not used again. It has no more texts to give.
    scan_folder(store, folder, data_dir, reader=DirectReader(FakeOcr()))


# The real engine. GitHub always runs these. Elsewhere they need scripts/get_model.py.

needs_ocr = pytest.mark.skipif(
    not ocr_is_installed() and "CI" not in os.environ,
    reason="the language files are not downloaded",
)


@pytest.fixture(scope="module")
def real() -> TesseractOcr:
    return TesseractOcr(OCR_DIR)


@needs_ocr
def test_real_ocr_finds_english_and_malay_scans(
    real: TesseractOcr, store: Store, docs: Path, data_dir: Path
) -> None:
    write_samples(docs)
    store.add_folder(docs)
    scan_folder(store, store.folders()[0], data_dir, reader=DirectReader(real))
    assert names(store, "cadar katil bantal") == ["IMG_2041.jpg"]
    assert names(store, "PX-7731") == ["Screenshot 12.png"]
    (hit,) = Searcher(store, None).search("rabies vaccine").hits
    assert (hit.name, hit.page) == ("scan_0110.pdf", 2)
    assert {Path(p.path).name: p.status for p in store.problems()}["shapes only.pdf"] == "no_text"


@needs_ocr
def test_real_ocr_ignores_a_picture_without_text(real: TesseractOcr) -> None:
    assert real.read(Image.effect_noise((1200, 800), 90)) == ""
    assert real.read(Image.new("L", (800, 600), 255)) == ""
