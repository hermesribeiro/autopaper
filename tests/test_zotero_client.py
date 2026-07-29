from autopaper_agent.config import ZoteroConfig, ZoteroSecrets
from autopaper_agent.zotero_client import build_zotero_client, fetch_collection_items


class FakeZotero:
    def __init__(self):
        self.calls = []

    def collection_items(self, collection_key):
        self.calls.append(("collection_items", collection_key))
        return [{"key": "ITEM1", "data": {"itemType": "journalArticle", "title": "Paper"}}]

    def children(self, item_key):
        self.calls.append(("children", item_key))
        return [{"key": "NOTE1", "data": {"itemType": "note", "note": "A note"}}]


def test_fetch_collection_items_returns_parent_items_and_notes():
    client = FakeZotero()

    items, notes_by_parent, pdfs_by_parent = fetch_collection_items(client, "ABCDEF")

    assert items[0]["key"] == "ITEM1"
    assert notes_by_parent["ITEM1"][0]["key"] == "NOTE1"
    assert pdfs_by_parent == {}
    assert client.calls == [("collection_items", "ABCDEF"), ("children", "ITEM1")]


def test_fetch_collection_items_returns_parent_items_notes_and_pdf_attachments():
    class FakeZoteroWithChildren:
        def __init__(self):
            self.calls = []

        def collection_items(self, collection_key):
            self.calls.append(("collection_items", collection_key))
            return [{"key": "ITEM1", "data": {"itemType": "journalArticle", "title": "Paper"}}]

        def children(self, item_key):
            self.calls.append(("children", item_key))
            return [
                {"key": "NOTE1", "data": {"itemType": "note", "note": "A note"}},
                {
                    "key": "PDF1",
                    "data": {
                        "itemType": "attachment",
                        "title": "paper.pdf",
                        "filename": "paper.pdf",
                        "contentType": "application/pdf",
                    },
                },
                {
                    "key": "HTML1",
                    "data": {
                        "itemType": "attachment",
                        "title": "snapshot.html",
                        "filename": "snapshot.html",
                        "contentType": "text/html",
                    },
                },
            ]

    client = FakeZoteroWithChildren()

    items, notes_by_parent, pdfs_by_parent = fetch_collection_items(client, "ABCDEF")

    assert items[0]["key"] == "ITEM1"
    assert notes_by_parent == {"ITEM1": [{"key": "NOTE1", "data": {"itemType": "note", "note": "A note"}}]}
    assert pdfs_by_parent["ITEM1"][0]["key"] == "PDF1"
    assert "HTML1" not in [item["key"] for item in pdfs_by_parent["ITEM1"]]
    assert client.calls == [("collection_items", "ABCDEF"), ("children", "ITEM1")]


def test_build_zotero_client_uses_config_and_secrets(monkeypatch):
    captured = {}

    class FakePyzotero:
        def __init__(self, library_id, library_type, api_key, local):
            captured["library_id"] = library_id
            captured["library_type"] = library_type
            captured["api_key"] = api_key
            captured["local"] = local

    monkeypatch.setattr("autopaper_agent.zotero_client.zotero.Zotero", FakePyzotero)

    client = build_zotero_client(
        ZoteroConfig(
            library_id="123456",
            library_type="user",
            local=True,
            collection_key="ABCDEF",
        ),
        ZoteroSecrets(api_key="secret"),
    )

    assert isinstance(client, FakePyzotero)
    assert captured == {
        "library_id": "123456",
        "library_type": "user",
        "api_key": "secret",
        "local": True,
    }
