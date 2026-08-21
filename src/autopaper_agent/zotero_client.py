"""Zotero API access and collection-scoped item discovery."""

from __future__ import annotations

from pyzotero import zotero

from autopaper_agent.config import ZoteroConfig, ZoteroSecrets
from autopaper_agent.pdfs import is_pdf_attachment


class ZoteroFetchError(Exception):
    """Raised when Zotero data cannot be retrieved."""


def build_zotero_client(config: ZoteroConfig, secrets: ZoteroSecrets):
    """Create a pyzotero client from validated application settings."""

    return zotero.Zotero(
        config.library_id,
        config.library_type,
        secrets.api_key,
        local=config.local,
    )


def fetch_collection_items(
    client,
    collection_key: str,
) -> tuple[list[dict], dict[str, list[dict]], dict[str, list[dict]]]:
    """Fetch parent items plus child notes and PDF attachments for one collection."""

    try:
        items = client.collection_items(collection_key)
        notes_by_parent: dict[str, list[dict]] = {}
        pdfs_by_parent: dict[str, list[dict]] = {}
        for item in items:
            key = item.get("key")
            if not key:
                continue
            children = client.children(key)
            notes = [
                child
                for child in children
                if child.get("data", {}).get("itemType") == "note"
            ]
            pdfs = [child for child in children if is_pdf_attachment(child)]
            if notes:
                notes_by_parent[key] = notes
            if pdfs:
                pdfs_by_parent[key] = pdfs
        return items, notes_by_parent, pdfs_by_parent
    except Exception as exc:
        raise ZoteroFetchError(f"Failed to fetch Zotero collection {collection_key}: {exc}") from exc
