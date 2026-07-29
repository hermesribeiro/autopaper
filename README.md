# autopaper-agent

Python/LlamaIndex agent for asking markdown-formatted questions about papers in a scoped Zotero collection.

## Setup

```bash
uv sync
cp autopaper.example.toml autopaper.toml
cp secrets.example.toml secrets.toml
```

Edit `autopaper.toml` with the Zotero library and collection settings. Edit `secrets.toml` with local credentials. Do not commit `secrets.toml`.

## Configuration

`autopaper-agent` always loads `autopaper.toml` and `secrets.toml` from the current working directory. Alternate config paths are not supported.

`autopaper.toml`:

```toml
[zotero]
library_id = "123456"
library_type = "user"
local = true
collection_key = "ABCDEF"

[index]
persist_dir = ".autopaper/index"

[llm]
model = "gpt-4o-mini"
```

`secrets.toml`:

```toml
[zotero]
api_key = "replace-with-zotero-api-key"

[openai]
api_key = "replace-with-openai-api-key"
```

## Run

Build the local index from the configured Zotero collection. Sync indexes metadata, abstracts, notes, and extractable PDF attachment text:

```bash
uv run autopaper-agent sync
```

To see sync progress while Zotero items are fetched, PDF text is extracted, and the index is built:

```bash
uv run autopaper-agent sync --verbose
```

Start the interactive chatbot:

```bash
uv run autopaper-agent chat
```

Type `exit` or `quit` to leave the chat.

## Scope

This version indexes Zotero metadata, abstracts, notes, and text extracted from PDF child attachments. Local Zotero attachment files are preferred. If a local file is unavailable, Zotero attachment download is used as a fallback.

Scanned/image-only PDFs are not OCRed. Unreadable, encrypted, malformed, or textless PDFs are skipped with warnings while the rest of the collection continues to sync.
