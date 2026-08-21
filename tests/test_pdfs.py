from io import BytesIO

from pypdf import PdfWriter

from autopaper_agent.pdfs import (
    PdfText,
    extract_pdf_text,
    extract_pdf_texts,
    is_pdf_attachment,
    load_attachment_pdf,
)


def test_is_pdf_attachment_accepts_content_type_and_filename():
    assert is_pdf_attachment(
        {"key": "PDF1", "data": {"itemType": "attachment", "contentType": "application/pdf"}}
    )
    assert is_pdf_attachment(
        {"key": "PDF2", "data": {"itemType": "attachment", "filename": "paper.pdf"}}
    )
    assert not is_pdf_attachment(
        {"key": "HTML1", "data": {"itemType": "attachment", "filename": "snapshot.html"}}
    )
    assert not is_pdf_attachment(
        {"key": "ITEM1", "data": {"itemType": "journalArticle", "filename": "paper.pdf"}}
    )


def test_load_attachment_pdf_prefers_readable_local_path(tmp_path):
    pdf_path = tmp_path / "paper.pdf"
    pdf_path.write_bytes(b"%PDF local bytes")

    class FakeClient:
        def file(self, item_key):
            raise AssertionError("download fallback should not be used")

    content = load_attachment_pdf(
        FakeClient(),
        {"key": "PDF1", "data": {"itemType": "attachment", "path": str(pdf_path)}},
    )

    assert content == b"%PDF local bytes"


def test_load_attachment_pdf_downloads_when_local_path_is_missing(tmp_path):
    missing_path = tmp_path / "missing.pdf"

    class FakeClient:
        def __init__(self):
            self.calls = []

        def file(self, item_key):
            self.calls.append(("file", item_key))
            return b"%PDF downloaded bytes"

    client = FakeClient()

    content = load_attachment_pdf(
        client,
        {"key": "PDF1", "data": {"itemType": "attachment", "path": str(missing_path)}},
    )

    assert content == b"%PDF downloaded bytes"
    assert client.calls == [("file", "PDF1")]


def test_extract_pdf_text_returns_empty_string_for_textless_pdf():
    buffer = BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    writer.write(buffer)

    assert extract_pdf_text(buffer.getvalue()) == ""


def test_extract_pdf_texts_groups_text_and_warns_for_textless_pdf(monkeypatch):
    warnings = []

    def fake_load_attachment_pdf(client, attachment):
        if attachment["key"] == "PDF1":
            return b"fake pdf bytes"
        return b"textless pdf bytes"

    def fake_extract_pdf_text(content):
        if content == b"fake pdf bytes":
            return "First page text Second page text"
        return ""

    monkeypatch.setattr("autopaper_agent.pdfs.load_attachment_pdf", fake_load_attachment_pdf)
    monkeypatch.setattr("autopaper_agent.pdfs.extract_pdf_text", fake_extract_pdf_text)

    result = extract_pdf_texts(
        object(),
        {
            "ITEM1": [
                {"key": "PDF1", "data": {"title": "paper.pdf"}},
                {"key": "PDF2", "data": {"title": "scan.pdf"}},
            ]
        },
        warn=warnings.append,
    )

    assert result == {"ITEM1": [PdfText("PDF1", "paper.pdf", "First page text Second page text")]}
    assert warnings == ["Skipped PDF PDF2 (scan.pdf) for ITEM1: no extractable text"]
