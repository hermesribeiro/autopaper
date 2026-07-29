# Zotero Ask-Your-Papers Agent Design

## Goal

Build the first usable version of `autopaper-agent`: a Python and LlamaIndex command-line agent that answers interactive questions about scientific papers stored in a scoped Zotero collection.

The first version indexes Zotero metadata, abstracts, and notes only. It does not ingest PDF attachments.

## User Workflow

The CLI exposes two commands:

```bash
uv run autopaper-agent sync
uv run autopaper-agent chat
```

`sync` retrieves the configured Zotero collection and persists a local LlamaIndex index.

`chat` loads the persisted index and starts an interactive chatbot that answers in markdown. It does not silently sync. If the index is missing, it tells the user to run `sync`.

## Configuration

The only accepted non-secret config file is `autopaper.toml` in the current working directory. There is no `--config` flag.

Example:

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

The only accepted secrets file is `secrets.toml` in the current working directory. There is no CLI flag for this path. `secrets.toml` must be ignored by git.

Example:

```toml
[zotero]
api_key = "..."

[openai]
api_key = "..."
```

Environment variables are not the primary secrets mechanism for v1. The application loads secrets from `secrets.toml` and sets provider credentials for libraries that expect environment variables, such as the OpenAI client.

## Architecture

`main.py` should become a thin CLI entrypoint. The implementation should be split into focused modules:

- `config.py`: load and validate `autopaper.toml` and `secrets.toml`.
- `zotero_client.py`: create the `pyzotero` client and fetch collection-scoped Zotero items.
- `documents.py`: convert Zotero item metadata, abstracts, and notes into LlamaIndex `Document` objects.
- `indexing.py`: build, persist, and load the LlamaIndex index.
- `chat.py`: run the interactive markdown-answering chat loop.

The package should keep external API details at the edges. Core conversion logic should be testable without live Zotero or OpenAI calls.

## Zotero Behavior

`sync` connects to Zotero through `pyzotero`.

Required settings:

- `zotero.library_id`
- `zotero.library_type`
- `zotero.collection_key`
- `zotero.local`
- `secrets.zotero.api_key`

The `local` setting selects the intended Zotero API mode. Local API is the default project posture, but online API support remains available through the same config shape.

The collection scope is mandatory. The agent should not index an entire Zotero library in v1.

Each indexed paper document should include useful markdown-friendly text assembled from available Zotero fields:

- title
- creators/authors
- publication title
- date/year
- DOI or URL
- abstract note
- child notes, when available

Document metadata should preserve stable Zotero identifiers such as item key, collection key, item type, title, authors, year, DOI, and URL when present.

## Chat Behavior

`chat` loads the persisted index from `index.persist_dir`, creates a LlamaIndex query or chat engine with the configured OpenAI model, and runs an interactive prompt loop.

The system behavior should tell the model to:

- answer only from indexed Zotero content where possible;
- say when the indexed collection does not contain enough evidence;
- format answers in markdown;
- cite paper titles or Zotero item identifiers in the answer when relevant.

The chat loop should exit cleanly on `exit`, `quit`, or EOF.

## Error Handling

The CLI should fail with clear, actionable messages for:

- missing `autopaper.toml`;
- missing `secrets.toml`;
- invalid TOML;
- missing required config or secret fields;
- unsupported `zotero.library_type`;
- missing or empty `zotero.collection_key`;
- Zotero connection/API failures;
- zero usable items returned by Zotero;
- missing persisted index when running `chat`;
- OpenAI credential or model initialization failures.

## Testing Strategy

Add focused tests before implementation:

- config loading succeeds for valid `autopaper.toml` and `secrets.toml`;
- config validation rejects missing required fields and unsupported values;
- Zotero item conversion produces useful document text and metadata from representative fixtures;
- note items are handled without requiring PDF attachments;
- `chat` reports a missing index instead of trying to sync implicitly.

Tests should not call live Zotero or OpenAI APIs.

## Out of Scope

The first version does not include:

- PDF attachment ingestion;
- automatic incremental sync;
- multi-collection indexing;
- background services or web UI;
- hosted deployment;
- conversation persistence across CLI runs.
