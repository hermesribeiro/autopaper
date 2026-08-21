"""PDF attachment detection, loading, and text extraction helpers."""

from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Callable

from pypdf import PdfReader


@dataclass(frozen=True)
class PdfText:
    """Text extracted from one Zotero PDF attachment."""

    attachment_key: str
    title: str
    text: str


@dataclass(frozen=True)
class PdfSkip:
    """Reason one Zotero PDF attachment could not provide usable text."""

    attachment_key: str
    title: str
    reason: str


def is_pdf_attachment(item: dict) -> bool:
    """Return whether a Zotero child item looks like a PDF attachment."""

    data = item.get("data", {})
    if data.get("itemType") != "attachment":
        return False

    content_type = str(data.get("contentType") or data.get("mimeType") or "").lower()
    if content_type == "application/pdf":
        return True

    for field in ("filename", "title", "path"):
        value = str(data.get(field) or "").lower()
        if value.endswith(".pdf"):
            return True

    return False


def attachment_title(attachment: dict) -> str:
    """Return the best display title for a Zotero PDF attachment."""

    data = attachment.get("data", {})
    return str(
        data.get("title") or data.get("filename") or attachment.get("key") or "PDF attachment"
    ).strip()


def local_pdf_path(attachment: dict) -> Path | None:
    """Return a readable local PDF path from Zotero attachment metadata, if present."""

    data = attachment.get("data", {})
    for field in ("path", "filename"):
        value = data.get(field)
        if not value:
            continue
        path = Path(str(value)).expanduser()
        if path.is_file():
            return path
    return None


def load_attachment_pdf(client, attachment: dict) -> bytes:
    """Load PDF bytes, preferring local Zotero storage before API download fallback."""

    path = local_pdf_path(attachment)
    if path is not None:
        return path.read_bytes()

    key = attachment.get("key") or attachment.get("data", {}).get("key")
    if not key:
        raise ValueError("PDF attachment is missing a Zotero key")

    content = client.file(str(key))
    if isinstance(content, bytes):
        return content
    if isinstance(content, str):
        possible_path = Path(content).expanduser()
        if possible_path.is_file():
            return possible_path.read_bytes()
        return content.encode("utf-8")
    raise TypeError(f"Unsupported Zotero file response for attachment {key}: {type(content).__name__}")


def extract_pdf_text(source: str | bytes | Path) -> str:
    """Extract normalized embedded text from PDF bytes or a filesystem path."""

    if isinstance(source, bytes):
        reader = PdfReader(BytesIO(source))
    else:
        reader = PdfReader(str(source))

    page_texts = []
    for page in reader.pages:
        text = page.extract_text() or ""
        normalized = _normalize_text(text)
        if normalized:
            page_texts.append(normalized)
    return "\n\n".join(page_texts)


def extract_pdf_texts(
    client,
    pdfs_by_parent: dict[str, list[dict]],
    warn: Callable[[str], None] = print,
) -> dict[str, list[PdfText]]:
    """Extract usable PDF text for each parent Zotero item, warning on skipped PDFs."""

    pdf_texts_by_parent: dict[str, list[PdfText]] = {}
    for parent_key, attachments in pdfs_by_parent.items():
        for attachment in attachments:
            key = str(attachment.get("key") or attachment.get("data", {}).get("key") or "")
            title = attachment_title(attachment)
            try:
                content = load_attachment_pdf(client, attachment)
                text = extract_pdf_text(content)
            except Exception as exc:
                warn(f"Skipped PDF {key or '<missing key>'} ({title}) for {parent_key}: {exc}")
                continue
            if not text:
                warn(f"Skipped PDF {key or '<missing key>'} ({title}) for {parent_key}: no extractable text")
                continue
            pdf_texts_by_parent.setdefault(parent_key, []).append(PdfText(key, title, text))
    return pdf_texts_by_parent


def _normalize_text(text: str) -> str:
    return "\n\n".join(" ".join(block.split()) for block in text.splitlines() if block.strip())
