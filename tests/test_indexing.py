import pytest
from llama_index.core import Document

from autopaper_agent.indexing import IndexError, ensure_documents, load_persisted_index


def test_ensure_documents_rejects_empty_list():
    with pytest.raises(IndexError, match="No usable Zotero items"):
        ensure_documents([])


def test_load_persisted_index_reports_missing_index(tmp_path):
    with pytest.raises(IndexError, match="No persisted index found"):
        load_persisted_index(tmp_path / "missing-index")


def test_ensure_documents_accepts_documents():
    ensure_documents([Document(text="Paper text", metadata={"zotero_key": "ITEM1"})])
