# PDF Ingestion Design

## Goal

Extend `autopaper-agent sync` so it can ingest text from PDF attachments in the configured Zotero collection and add that text to the persisted LlamaIndex index. After syncing, `autopaper-agent chat` should be able to answer prompts using metadata, abstracts, notes, and extracted PDF full text.

## User Workflow

The existing commands remain unchanged:

```bash
uv run autopaper-agent sync
uv run autopaper-agent chat
```

`sync` automatically includes PDF attachment text when usable PDFs are available. It prefers local Zotero attachment files and falls back to downloading attachment content through the Zotero client when local access is unavailable.

`chat` continues to load the previously synced index. It does not fetch PDFs, extract text, or silently sync.

## Scope

In scope:

- discover PDF child attachments for each parent Zotero item in the configured collection;
- prefer local attachment files when Zotero provides a readable local path;
- fall back to Zotero attachment download when local PDF access is unavailable;
- extract text from readable PDFs during `sync`;
- append extracted PDF text to the corresponding parent paper document;
- preserve attachment identifiers and extraction status in metadata where practical;
- skip unreadable or textless PDFs without failing the whole sync;
- document the behavior in the README.

Out of scope:

- caching downloaded PDFs outside the existing persisted index;
- incremental sync or attachment-level invalidation;
- OCR for scanned/image-only PDFs;
- indexing PDFs that are not child attachments of papers in the configured collection;
- changing the `chat` command workflow.

## Architecture

The current module boundaries should remain intact:

- `zotero_client.py`: fetch collection parent items, child notes, and child PDF attachment metadata; provide attachment bytes through local-first/download-fallback behavior.
- `pdfs.py`: extract normalized text from PDF bytes or local PDF paths.
- `documents.py`: convert parent Zotero items, notes, and extracted PDF text into LlamaIndex `Document` objects.
- `main.py`: orchestrate sync by fetching Zotero data, extracting PDFs, converting documents, and building the persisted index.
- `indexing.py`: continue to build, persist, and load the index without PDF-specific behavior.

The feature should keep external I/O at the edges. PDF extraction and document conversion should be testable without live Zotero, local Zotero storage, OpenAI, or network calls.

## Data Flow

`sync` should:

1. load settings and configure the LLM/embedding model;
2. build the Zotero client;
3. fetch collection parent items and child notes;
4. discover PDF child attachments grouped by parent Zotero key;
5. for each PDF attachment, try to open a readable local PDF path first;
6. when local access is unavailable, download the attachment through Zotero;
7. extract text from each usable PDF;
8. group extracted PDF text by parent Zotero key;
9. build one parent `Document` per non-attachment/non-note Zotero item, appending notes and PDF text;
10. rebuild and persist the LlamaIndex index.

The document text should keep the existing markdown-oriented structure and add PDF content after notes:

```markdown
# Paper Title

**Authors:** ...

## Notes

...

## PDF Full Text

### paper.pdf

Extracted PDF text...
```

If multiple PDF attachments exist for a parent item, include each attachment under its own subheading.

## Zotero Attachment Handling

Attachment discovery should use each parent item key and inspect child items where `data.itemType == "attachment"` and the attachment appears to be a PDF. PDF detection can use available Zotero fields such as `contentType == "application/pdf"`, `mimeType == "application/pdf"`, or a `.pdf` filename/title/path.

Local access is preferred when the attachment data contains a readable file path. The implementation should support the common Zotero attachment fields exposed by `pyzotero` and keep the path handling isolated so additional Zotero field variants can be added later.

When no readable local path exists, the implementation should use the Zotero client to download attachment content. Download support should be wrapped in a small helper so tests can use a fake client and so pyzotero API differences are contained in one place.

## PDF Extraction

Use a Python PDF text extraction dependency that works offline and can be driven from bytes or file paths. `pypdf` is the preferred initial dependency because it is lightweight and sufficient for text-based PDFs.

Extraction should:

- read all available pages in order;
- normalize whitespace enough to avoid broken prompt context;
- return empty text for textless PDFs;
- raise or return structured failure information for malformed/encrypted PDFs so sync can warn and continue.

OCR is intentionally excluded. Scanned PDFs with no embedded text should be skipped with a warning.

## Error Handling

PDF attachment failures should be non-fatal. `sync` should continue when an individual PDF is:

- missing locally;
- unavailable for download;
- malformed;
- encrypted;
- textless;
- unreadable due to filesystem permissions.

The CLI should print concise warnings that identify the parent Zotero key and attachment key/title when practical. A collection with usable metadata but no extractable PDFs should still build an index. A collection with zero usable parent documents should still fail through the existing index validation path.

## Metadata

Parent document metadata should preserve the existing fields and add PDF-related metadata where practical:

- `pdf_attachment_keys`: Zotero keys for attachments that produced text;
- `pdf_attachment_titles`: attachment titles or filenames that produced text;
- `pdf_text_available`: boolean indicating whether any PDF text was added.

The initial implementation does not need per-page citation metadata.

## Testing Strategy

Tests must not call live Zotero, OpenAI, or external network services.

Add focused tests for:

- Zotero fetching groups PDF attachments by parent item key while still grouping notes;
- PDF detection accepts obvious PDF attachment metadata and rejects non-PDF attachments;
- local-first attachment loading uses a readable local PDF path before download fallback;
- download fallback is used when no readable local path is available;
- PDF extraction returns normalized text for a small text-based PDF fixture or controlled parser seam;
- malformed/textless PDF handling produces a skip result rather than failing the whole sync;
- `documents_from_items` appends extracted PDF text to the matching parent paper document and marks metadata;
- `run_sync` passes extracted PDF text into document conversion before building the index.

Run the full test suite after implementation:

```bash
uv run pytest
```

## Documentation

Update the README scope and run sections to explain:

- `sync` now indexes PDF attachment text when extractable;
- local Zotero files are preferred;
- Zotero download is used as a fallback;
- scanned/image-only PDFs are not OCRed;
- unreadable PDFs are skipped with warnings.
