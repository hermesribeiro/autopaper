from autopaper_agent.documents import documents_from_items
from autopaper_agent.pdfs import PdfText


def test_documents_from_items_includes_metadata_abstract_and_notes():
    items = [
        {
            "key": "ITEM1",
            "data": {
                "itemType": "journalArticle",
                "title": "A Useful Paper",
                "creators": [
                    {"creatorType": "author", "firstName": "Ada", "lastName": "Lovelace"},
                    {"creatorType": "author", "name": "Research Group"},
                ],
                "publicationTitle": "Journal of Useful Results",
                "date": "2024-03-15",
                "DOI": "10.1234/example",
                "url": "https://example.test/paper",
                "abstractNote": "This paper studies useful examples.",
            },
        }
    ]
    notes = {
        "ITEM1": [
            {
                "key": "NOTE1",
                "data": {
                    "itemType": "note",
                    "note": "<p>Important note about methodology.</p>",
                },
            }
        ]
    }

    docs = documents_from_items(items, notes)

    assert len(docs) == 1
    text = docs[0].text
    assert "# A Useful Paper" in text
    assert "Ada Lovelace; Research Group" in text
    assert "This paper studies useful examples." in text
    assert "Important note about methodology." in text
    assert docs[0].metadata["zotero_key"] == "ITEM1"
    assert docs[0].metadata["year"] == "2024"
    assert docs[0].metadata["doi"] == "10.1234/example"


def test_documents_from_items_skips_attachment_items():
    docs = documents_from_items(
        [
            {"key": "PDF1", "data": {"itemType": "attachment", "title": "paper.pdf"}},
            {"key": "ITEM2", "data": {"itemType": "book", "title": "A Book"}},
        ]
    )

    assert len(docs) == 1
    assert docs[0].metadata["zotero_key"] == "ITEM2"


def test_documents_from_items_appends_pdf_full_text_and_metadata():
    items = [
        {
            "key": "ITEM1",
            "data": {
                "itemType": "journalArticle",
                "title": "A PDF Paper",
                "abstractNote": "Metadata abstract.",
            },
        }
    ]
    pdf_texts = {
        "ITEM1": [
            PdfText("PDF1", "paper.pdf", "The full text discusses experiments."),
            PdfText("PDF2", "appendix.pdf", "The appendix includes tables."),
        ]
    }

    docs = documents_from_items(items, pdf_texts_by_parent=pdf_texts)

    assert len(docs) == 1
    assert "## PDF Full Text" in docs[0].text
    assert "### paper.pdf" in docs[0].text
    assert "The full text discusses experiments." in docs[0].text
    assert "### appendix.pdf" in docs[0].text
    assert docs[0].metadata["pdf_attachment_keys"] == ["PDF1", "PDF2"]
    assert docs[0].metadata["pdf_attachment_titles"] == ["paper.pdf", "appendix.pdf"]
    assert docs[0].metadata["pdf_text_available"] is True
