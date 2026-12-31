"""Reading each file type, including damaged and unusual files."""

import io
import zipfile

import docx
import pytest

from filefinder import readers
from filefinder.readers import Page, UnreadableDocument, clean, read_document
from make_samples import pdf, samples, scanned_pdf, word


def test_pdf_keeps_page_numbers() -> None:
    document = read_document(".pdf", pdf(["First page"], ["Second page"]))
    assert document.pages == [Page(1, "First page"), Page(2, "Second page")]
    assert document.status == "ok"


def test_pdf_with_a_blank_page_keeps_later_numbers_correct() -> None:
    document = read_document(".pdf", pdf(["One"], [], ["Three"]))
    assert document.pages[2] == Page(3, "Three")


def test_docx_reads_paragraphs_and_tables_in_order() -> None:
    document = read_document(".docx", word(["Bil Elektrik"], [["Jumlah", "RM 128.40"]]))
    assert document.pages == [Page(None, "Bil Elektrik\nJumlah | RM 128.40")]


def test_docx_reads_merged_cells_once() -> None:
    source = docx.Document()
    table = source.add_table(rows=1, cols=3)
    table.cell(0, 0).merge(table.cell(0, 2)).text = "Total"
    buffer = io.BytesIO()
    source.save(buffer)
    assert read_document(".docx", buffer.getvalue()).pages[0].text == "Total"


@pytest.mark.parametrize("extension", [".txt", ".md"])
@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16", "cp1252"])
def test_text_encodings(extension: str, encoding: str) -> None:
    document = read_document(extension, "Café résumé".encode(encoding))
    assert document.pages == [Page(None, "Café résumé")]


@pytest.mark.parametrize(
    ("extension", "data", "status"),
    [
        (".pdf", samples()["broken.pdf"], "broken"),
        (".pdf", pdf(["Hello"])[:200], "broken"),
        (".pdf", samples()["locked.pdf"], "protected"),
        (".docx", b"not a zip file", "broken"),
        (".docx", word(["Hello"])[:500], "broken"),
        (".docx", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 600, "protected"),
        (".txt", b"MZ\x00\x01\x02binary", "broken"),
    ],
)
def test_unreadable_files_get_a_clear_reason(extension: str, data: bytes, status: str) -> None:
    with pytest.raises(UnreadableDocument) as caught:
        read_document(extension, data)
    assert caught.value.status == status
    assert str(caught.value).endswith(".")


@pytest.mark.parametrize("extension", [".pdf", ".docx", ".txt", ".md"])
def test_empty_file(extension: str) -> None:
    document = read_document(extension, b"")
    assert (document.pages, document.status) == ([], "empty")


def test_file_with_only_spaces_is_empty() -> None:
    assert read_document(".txt", b" \n\t ").status == "empty"


def test_scan_is_recognised() -> None:
    assert read_document(".pdf", scanned_pdf()).status == "scan"


def test_zip_file_that_is_not_word_is_broken() -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("hello.txt", "hi")
    with pytest.raises(UnreadableDocument, match="damaged"):
        read_document(".docx", buffer.getvalue())


def test_docx_that_unpacks_to_a_huge_size_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(readers, "MAX_UNZIPPED_BYTES", 1_000_000)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("word/document.xml", b"0" * 2_000_000)
    assert len(buffer.getvalue()) < 10_000
    with pytest.raises(UnreadableDocument) as caught:
        read_document(".docx", buffer.getvalue())
    assert caught.value.status == "too_large"


def test_large_file_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(readers, "MAX_FILE_BYTES", 10)
    with pytest.raises(UnreadableDocument, match="too large"):
        read_document(".txt", b"x" * 11)


def test_long_files_are_partly_read_and_say_so(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(readers, "MAX_PAGES", 2)
    document = read_document(".pdf", pdf(["a"], ["b"], ["c"]))
    assert document.status == "partial"
    assert document.message == "Only the first 2 of 3 pages were read."

    monkeypatch.setattr(readers, "MAX_TEXT_CHARS", 5)
    document = read_document(".txt", b"123456789")
    assert (document.status, document.pages[0].text) == ("partial", "12345")


def test_clean_joins_split_words_and_removes_control_characters() -> None:
    assert clean("insur\ufffe\r\nance") == "insurance"
    assert clean("o\ufb03ce") == "office"
    assert clean("a\x03b\x00c\r\nd") == "abc\nd"
