from autopaper_agent.documents import documents_from_items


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
