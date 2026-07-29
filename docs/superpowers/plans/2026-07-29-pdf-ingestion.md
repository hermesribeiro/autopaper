# PDF Ingestion Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add PDF attachment text ingestion to `autopaper-agent sync` so prompts can use Zotero metadata, abstracts, notes, and extracted PDF full text.

**Architecture:** Keep `sync` as the only ingestion command. Extend Zotero fetching to return notes and PDF attachment metadata, add a focused `pdfs.py` module for PDF detection/loading/extraction, pass extracted PDF text into `documents_from_items`, and keep index persistence unchanged.

**Tech Stack:** Python 3.11+, pyzotero, LlamaIndex, OpenAI embeddings, pytest, pypdf.

## Global Constraints

- Existing CLI commands remain unchanged: `uv run autopaper-agent sync` and `uv run autopaper-agent chat`.
- `sync` automatically includes PDF attachment text when usable PDFs are available.
- Local Zotero attachment files are preferred; Zotero attachment download is the fallback.
- `chat` does not fetch PDFs, extract text, or silently sync.
- No downloaded PDF cache outside the existing persisted index.
- No OCR for scanned/image-only PDFs.
- PDF attachment failures are non-fatal and should emit concise warnings.
- Tests must not call live Zotero, OpenAI, or external network services.

---

## File Structure

- Create `src/autopaper_agent/pdfs.py`: PDF attachment metadata helpers, local-first/download-fallback loading, pypdf extraction, and extraction result types.
- Create `tests/test_pdfs.py`: offline unit tests for PDF detection, local/download loading, extraction success, and skip results.
- Modify `src/autopaper_agent/zotero_client.py`: return PDF attachments grouped by parent key along with parent items and notes.
- Modify `tests/test_zotero_client.py`: verify notes and PDF attachment grouping with a fake client.
- Modify `src/autopaper_agent/documents.py`: accept extracted PDF text grouped by parent key and append it to parent documents.
- Modify `tests/test_documents.py`: verify PDF full text and PDF metadata in produced LlamaIndex documents.
- Modify `src/autopaper_agent/main.py`: orchestrate PDF extraction during `run_sync`.
- Modify `tests/test_main.py`: verify `run_sync` passes extracted PDF text into document conversion and emits warnings for skipped PDFs.
- Modify `pyproject.toml` and `uv.lock`: add `pypdf`.
- Modify `README.md`: document automatic PDF ingestion, local-first behavior, fallback download, and no OCR.

---

### Task 1: Zotero PDF Attachment Discovery

**Files:**
- Modify: `src/autopaper_agent/zotero_client.py`
- Modify: `tests/test_zotero_client.py`

**Interfaces:**
- Consumes: existing `fetch_collection_items(client, collection_key: str)`
- Produces: `fetch_collection_items(client, collection_key: str) -> tuple[list[dict], dict[str, list[dict]], dict[str, list[dict]]]`

- [ ] **Step 1: Write the failing test for notes and PDF attachments grouped by parent**

Add this test to `tests/test_zotero_client.py`:

```python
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
```

Update the existing `test_fetch_collection_items_returns_parent_items_and_notes` expectation to unpack the third return value:

```python
items, notes_by_parent, pdfs_by_parent = fetch_collection_items(client, "ABCDEF")

assert pdfs_by_parent == {}
```

- [ ] **Step 2: Run the Zotero client tests to verify failure**

Run:

```bash
uv run pytest tests/test_zotero_client.py -v
```

Expected: FAIL because `fetch_collection_items` currently returns two values and does not group PDF attachments.

- [ ] **Step 3: Implement PDF attachment grouping**

Modify `src/autopaper_agent/zotero_client.py`:

```python
from autopaper_agent.pdfs import is_pdf_attachment


def fetch_collection_items(client, collection_key: str) -> tuple[list[dict], dict[str, list[dict]], dict[str, list[dict]]]:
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
```

- [ ] **Step 4: Add the minimal `is_pdf_attachment` seam**

Create `src/autopaper_agent/pdfs.py` with the detection helper needed by this task:

```python
from __future__ import annotations


def is_pdf_attachment(item: dict) -> bool:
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
```

- [ ] **Step 5: Run the Zotero client tests to verify pass**

Run:

```bash
uv run pytest tests/test_zotero_client.py -v
```

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add src/autopaper_agent/zotero_client.py src/autopaper_agent/pdfs.py tests/test_zotero_client.py
git commit -m "Discover Zotero PDF attachments"
```

---

### Task 2: PDF Loading and Text Extraction

**Files:**
- Modify: `src/autopaper_agent/pdfs.py`
- Create: `tests/test_pdfs.py`
- Modify: `pyproject.toml`
- Modify: `uv.lock`

**Interfaces:**
- Consumes: `is_pdf_attachment(item: dict) -> bool`
- Produces: `PdfText`, `PdfSkip`, `extract_pdf_text(source: str | bytes | Path) -> str`, `load_attachment_pdf(client, attachment: dict) -> bytes`, `extract_pdf_texts(client, pdfs_by_parent: dict[str, list[dict]], warn: Callable[[str], None] = print) -> dict[str, list[PdfText]]`

- [ ] **Step 1: Add pypdf dependency**

Run:

```bash
uv add pypdf
```

Expected: `pyproject.toml` and `uv.lock` include `pypdf`.

- [ ] **Step 2: Write failing tests for detection and local-first loading**

Create `tests/test_pdfs.py`:

```python
from pathlib import Path

import pytest

from autopaper_agent.pdfs import is_pdf_attachment, load_attachment_pdf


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
```

- [ ] **Step 3: Run PDF tests to verify failure**

Run:

```bash
uv run pytest tests/test_pdfs.py -v
```

Expected: FAIL because `load_attachment_pdf` does not exist.

- [ ] **Step 4: Implement local-first/download-fallback loading**

Add to `src/autopaper_agent/pdfs.py`:

```python
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Callable


@dataclass(frozen=True)
class PdfText:
    attachment_key: str
    title: str
    text: str


@dataclass(frozen=True)
class PdfSkip:
    attachment_key: str
    title: str
    reason: str


def attachment_title(attachment: dict) -> str:
    data = attachment.get("data", {})
    return str(data.get("title") or data.get("filename") or attachment.get("key") or "PDF attachment").strip()


def local_pdf_path(attachment: dict) -> Path | None:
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
```

- [ ] **Step 5: Run PDF tests to verify pass for loading**

Run:

```bash
uv run pytest tests/test_pdfs.py -v
```

Expected: PASS.

- [ ] **Step 6: Write failing tests for text extraction and skip warnings**

Append to `tests/test_pdfs.py`:

```python
from io import BytesIO

from pypdf import PdfWriter

from autopaper_agent.pdfs import PdfText, extract_pdf_text, extract_pdf_texts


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
```

- [ ] **Step 7: Run PDF tests to verify extraction failure**

Run:

```bash
uv run pytest tests/test_pdfs.py -v
```

Expected: FAIL because `extract_pdf_text` and `extract_pdf_texts` do not exist.

- [ ] **Step 8: Implement extraction and warning orchestration**

Add to `src/autopaper_agent/pdfs.py`:

```python
from pypdf import PdfReader


def _normalize_text(text: str) -> str:
    return "\n\n".join(" ".join(block.split()) for block in text.splitlines() if block.strip())


def extract_pdf_text(source: str | bytes | Path) -> str:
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
```

- [ ] **Step 9: Run PDF tests and existing Zotero tests**

Run:

```bash
uv run pytest tests/test_pdfs.py tests/test_zotero_client.py -v
```

Expected: PASS.

- [ ] **Step 10: Commit**

```bash
git add pyproject.toml uv.lock src/autopaper_agent/pdfs.py tests/test_pdfs.py
git commit -m "Extract text from Zotero PDF attachments"
```

---

### Task 3: Add PDF Text to LlamaIndex Documents

**Files:**
- Modify: `src/autopaper_agent/documents.py`
- Modify: `tests/test_documents.py`

**Interfaces:**
- Consumes: `PdfText(attachment_key: str, title: str, text: str)`
- Produces: `documents_from_items(items: list[dict], notes_by_parent: dict[str, list[dict]] | None = None, pdf_texts_by_parent: dict[str, list[PdfText]] | None = None) -> list[Document]`

- [ ] **Step 1: Write failing document conversion test for PDF full text**

Add to `tests/test_documents.py`:

```python
from autopaper_agent.pdfs import PdfText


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
```

- [ ] **Step 2: Run document tests to verify failure**

Run:

```bash
uv run pytest tests/test_documents.py -v
```

Expected: FAIL because `documents_from_items` does not accept `pdf_texts_by_parent`.

- [ ] **Step 3: Implement PDF text appending and metadata**

Modify `src/autopaper_agent/documents.py`:

```python
from autopaper_agent.pdfs import PdfText


def documents_from_items(
    items: list[dict],
    notes_by_parent: dict[str, list[dict]] | None = None,
    pdf_texts_by_parent: dict[str, list[PdfText]] | None = None,
) -> list[Document]:
    notes_by_parent = notes_by_parent or {}
    pdf_texts_by_parent = pdf_texts_by_parent or {}
    documents: list[Document] = []
```

Inside the per-item loop, after the notes block:

```python
        pdf_texts = pdf_texts_by_parent.get(key, [])
        if pdf_texts:
            parts.append("## PDF Full Text")
            for pdf_text in pdf_texts:
                parts.append(f"### {pdf_text.title}")
                parts.append(pdf_text.text)
```

Replace the existing metadata dict with:

```python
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
```

- [ ] **Step 4: Run document tests to verify pass**

Run:

```bash
uv run pytest tests/test_documents.py -v
```

Expected: PASS.

- [ ] **Step 5: Run chat/indexing tests for regression coverage**

Run:

```bash
uv run pytest tests/test_chat.py tests/test_indexing.py -v
```

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add src/autopaper_agent/documents.py tests/test_documents.py
git commit -m "Add PDF text to paper documents"
```

---

### Task 4: Wire PDF Extraction into Sync

**Files:**
- Modify: `src/autopaper_agent/main.py`
- Modify: `tests/test_main.py`

**Interfaces:**
- Consumes: `fetch_collection_items(...) -> tuple[items, notes_by_parent, pdfs_by_parent]`
- Consumes: `extract_pdf_texts(client, pdfs_by_parent, warn=print) -> dict[str, list[PdfText]]`
- Consumes: `documents_from_items(items, notes_by_parent, pdf_texts_by_parent)`
- Produces: `run_sync()` that includes extracted PDF text during index build

- [ ] **Step 1: Write failing sync orchestration test**

Modify `test_cli_sync_orchestrates_modules` in `tests/test_main.py`:

```python
    monkeypatch.setattr(
        main,
        "fetch_collection_items",
        lambda client, key: (
            [{"key": "ITEM1", "data": {"title": "Paper"}}],
            {"ITEM1": [{"key": "NOTE1", "data": {"note": "A note"}}]},
            {"ITEM1": [{"key": "PDF1", "data": {"title": "paper.pdf"}}]},
        ),
    )
    monkeypatch.setattr(
        main,
        "extract_pdf_texts",
        lambda client, pdfs, warn: {"ITEM1": ["pdf text"]},
    )
    monkeypatch.setattr(
        main,
        "documents_from_items",
        lambda items, notes, pdf_texts_by_parent=None: [("doc", pdf_texts_by_parent)],
    )
```

Update the final assertion:

```python
    assert calls == [
        ("llm", "gpt-4o-mini"),
        ("index", [("doc", {"ITEM1": ["pdf text"]})], "index-dir"),
    ]
```

- [ ] **Step 2: Run main tests to verify failure**

Run:

```bash
uv run pytest tests/test_main.py -v
```

Expected: FAIL because `run_sync` still unpacks two values and does not call `extract_pdf_texts`.

- [ ] **Step 3: Implement sync orchestration**

Modify imports in `src/autopaper_agent/main.py`:

```python
from autopaper_agent.pdfs import extract_pdf_texts
```

Modify `run_sync()`:

```python
    items, notes_by_parent, pdfs_by_parent = fetch_collection_items(client, settings.zotero.collection_key)
    pdf_texts_by_parent = extract_pdf_texts(client, pdfs_by_parent, warn=lambda message: print(f"Warning: {message}"))
    documents = documents_from_items(items, notes_by_parent, pdf_texts_by_parent)
```

Keep the existing build and success message unchanged.

- [ ] **Step 4: Run main tests to verify pass**

Run:

```bash
uv run pytest tests/test_main.py -v
```

Expected: PASS.

- [ ] **Step 5: Run affected tests together**

Run:

```bash
uv run pytest tests/test_main.py tests/test_documents.py tests/test_zotero_client.py tests/test_pdfs.py -v
```

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add src/autopaper_agent/main.py tests/test_main.py
git commit -m "Wire PDF extraction into sync"
```

---

### Task 5: Documentation and CLI Message Update

**Files:**
- Modify: `README.md`
- Modify: `tests/test_main.py`
- Modify: `src/autopaper_agent/main.py`

**Interfaces:**
- Consumes: `documents_from_items` output count still represents parent Zotero items
- Produces: sync output that mentions PDFs are attempted during sync

- [ ] **Step 1: Write failing test for sync status text**

Add to `tests/test_main.py`:

```python
def test_cli_sync_reports_pdf_ingestion_attempt(monkeypatch, capsys):
    settings = type(
        "Settings",
        (),
        {
            "zotero": type("Zotero", (), {"collection_key": "ABCDEF"})(),
            "zotero_secrets": object(),
            "index": type("Index", (), {"persist_dir": "index-dir"})(),
            "llm": type("LLM", (), {"model": "gpt-4o-mini"})(),
            "openai_secrets": type("OpenAISecrets", (), {"api_key": "openai-secret"})(),
        },
    )()

    monkeypatch.setattr(main, "load_settings", lambda: settings)
    monkeypatch.setattr(main, "configure_llm", lambda loaded_settings: None)
    monkeypatch.setattr(main, "build_zotero_client", lambda config, secrets: "client")
    monkeypatch.setattr(main, "fetch_collection_items", lambda client, key: ([{"key": "ITEM1", "data": {"title": "Paper"}}], {}, {}))
    monkeypatch.setattr(main, "extract_pdf_texts", lambda client, pdfs, warn: {})
    monkeypatch.setattr(main, "documents_from_items", lambda items, notes, pdf_texts_by_parent=None: ["doc"])
    monkeypatch.setattr(main, "build_and_persist_index", lambda docs, path: None)

    main.cli(["sync"])

    output = capsys.readouterr().out
    assert "PDF attachments were checked" in output
```

- [ ] **Step 2: Run main tests to verify failure**

Run:

```bash
uv run pytest tests/test_main.py::test_cli_sync_reports_pdf_ingestion_attempt -v
```

Expected: FAIL because the sync message does not mention PDF attachments.

- [ ] **Step 3: Update sync status text**

Modify the final print in `run_sync()`:

```python
    print(f"Synced {len(documents)} Zotero items to {settings.index.persist_dir}. PDF attachments were checked when present.")
```

- [ ] **Step 4: Update README**

Modify the `Run` section in `README.md`:

```markdown
Build the local index from the configured Zotero collection. Sync indexes metadata, abstracts, notes, and extractable PDF attachment text:
```

Modify the `Scope` section:

```markdown
This version indexes Zotero metadata, abstracts, notes, and text extracted from PDF child attachments. Local Zotero attachment files are preferred. If a local file is unavailable, Zotero attachment download is used as a fallback.

Scanned/image-only PDFs are not OCRed. Unreadable, encrypted, malformed, or textless PDFs are skipped with warnings while the rest of the collection continues to sync.
```

- [ ] **Step 5: Run main test and inspect README diff**

Run:

```bash
uv run pytest tests/test_main.py::test_cli_sync_reports_pdf_ingestion_attempt -v
git diff -- README.md src/autopaper_agent/main.py tests/test_main.py
```

Expected: pytest PASS and README diff contains the PDF ingestion scope text.

- [ ] **Step 6: Commit**

```bash
git add README.md src/autopaper_agent/main.py tests/test_main.py
git commit -m "Document PDF ingestion during sync"
```

---

### Task 6: Full Verification

**Files:**
- Verify all modified files

**Interfaces:**
- Consumes: all previous task outputs
- Produces: complete verified PDF ingestion feature

- [ ] **Step 1: Run the full test suite**

Run:

```bash
uv run pytest
```

Expected: PASS.

- [ ] **Step 2: Check formatting and final diff**

Run:

```bash
git status --short
git diff --stat HEAD~5..HEAD
```

Expected: only intentional committed changes are present, and the diff stat includes `pdfs.py`, relevant tests, README, pyproject, and lockfile.

- [ ] **Step 3: Manual smoke test with mocked credentials not required**

Do not run live `uv run autopaper-agent sync` unless valid local Zotero/OpenAI credentials are available. The required verification for this implementation is the offline pytest suite.

- [ ] **Step 4: Report completion**

Summarize:

```text
Implemented PDF ingestion for sync. Verified with `uv run pytest`.
PDF failures are non-fatal warnings; scanned PDFs without embedded text are skipped because OCR is out of scope.
```

