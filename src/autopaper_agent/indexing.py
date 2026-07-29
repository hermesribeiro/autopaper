from __future__ import annotations

from pathlib import Path

from llama_index.core import StorageContext, VectorStoreIndex, load_index_from_storage
from llama_index.core.schema import Document


class IndexError(Exception):
    """Raised when the local paper index cannot be built or loaded."""


def ensure_documents(documents: list[Document]) -> None:
    if not documents:
        raise IndexError("No usable Zotero items were returned for the configured collection")


def build_and_persist_index(documents: list[Document], persist_dir: Path) -> None:
    ensure_documents(documents)
    persist_dir.mkdir(parents=True, exist_ok=True)
    index = VectorStoreIndex.from_documents(documents)
    index.storage_context.persist(persist_dir=str(persist_dir))


def load_persisted_index(persist_dir: Path):
    if not persist_dir.exists():
        raise IndexError(f"No persisted index found at {persist_dir}. Run `uv run autopaper-agent sync` first.")
    storage_context = StorageContext.from_defaults(persist_dir=str(persist_dir))
    return load_index_from_storage(storage_context)
