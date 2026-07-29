"""Conversion from Zotero API records into LlamaIndex documents."""

from __future__ import annotations

from html.parser import HTMLParser

from llama_index.core import Document

from autopaper_agent.pdfs import PdfText


def documents_from_items(
    items: list[dict],
    notes_by_parent: dict[str, list[dict]] | None = None,
    pdf_texts_by_parent: dict[str, list[PdfText]] | None = None,
) -> list[Document]:
    """Build markdown-oriented LlamaIndex documents from Zotero items and extracted text."""

    notes_by_parent = notes_by_parent or {}
    pdf_texts_by_parent = pdf_texts_by_parent or {}
    documents: list[Document] = []

    for item in items:
        data = item.get("data", {})
        item_type = data.get("itemType", "")
        if item_type in {"attachment", "note"}:
            continue

        key = item.get("key") or data.get("key", "")
        title = _clean(data.get("title")) or "Untitled"
        authors = _format_creators(data.get("creators", []))
        year = _year(data.get("date", ""))
        doi = _clean(data.get("DOI"))
        url = _clean(data.get("url"))

        parts = [f"# {title}"]
        _append(parts, "Authors", authors)
        _append(parts, "Publication", _clean(data.get("publicationTitle")))
        _append(parts, "Date", _clean(data.get("date")))
        _append(parts, "DOI", doi)
        _append(parts, "URL", url)
        _append(parts, "Abstract", _clean(data.get("abstractNote")))

        note_texts = [
            _strip_html(note.get("data", {}).get("note", ""))
            for note in notes_by_parent.get(key, [])
        ]
        note_texts = [note for note in note_texts if note]
        if note_texts:
            parts.append("## Notes")
            parts.extend(note_texts)

        pdf_texts = pdf_texts_by_parent.get(key, [])
        if pdf_texts:
            parts.append("## PDF Full Text")
            for pdf_text in pdf_texts:
                parts.append(f"### {pdf_text.title}")
                parts.append(pdf_text.text)

        documents.append(
            Document(
                text="\n\n".join(parts),
                metadata={
                    "zotero_key": key,
                    "item_type": item_type,
                    "title": title,
                    "authors": authors,
                    "year": year,
                    "doi": doi,
                    "url": url,
                    "pdf_attachment_keys": [pdf_text.attachment_key for pdf_text in pdf_texts],
                    "pdf_attachment_titles": [pdf_text.title for pdf_text in pdf_texts],
                    "pdf_text_available": bool(pdf_texts),
                },
            )
        )

    return documents


def _append(parts: list[str], label: str, value: str) -> None:
    if value:
        parts.append(f"**{label}:** {value}")


def _format_creators(creators: list[dict]) -> str:
    names: list[str] = []
    for creator in creators:
        if creator.get("creatorType") != "author":
            continue
        if creator.get("name"):
            names.append(str(creator["name"]).strip())
            continue
        full_name = " ".join(
            part for part in [creator.get("firstName", ""), creator.get("lastName", "")] if part
        ).strip()
        if full_name:
            names.append(full_name)
    return "; ".join(names)


def _year(date: str) -> str:
    return date[:4] if len(date) >= 4 and date[:4].isdigit() else ""


def _clean(value: object) -> str:
    return str(value).strip() if value else ""


def _strip_html(value: str) -> str:
    parser = _HTMLTextExtractor()
    parser.feed(value)
    return " ".join(parser.text.split())


class _HTMLTextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.text = ""

    def handle_data(self, data: str) -> None:
        self.text += f" {data}"
