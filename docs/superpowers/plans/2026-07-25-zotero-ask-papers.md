# Zotero Ask-Your-Papers Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a Python/LlamaIndex CLI agent that syncs metadata, abstracts, and notes from one Zotero collection into a persisted local index, then answers interactive markdown questions over that index.

**Architecture:** Keep the CLI thin and move behavior into focused modules for config, Zotero access, document conversion, indexing, and chat. `sync` builds and persists the index explicitly; `chat` only loads an existing index and starts an interactive loop.

**Tech Stack:** Python 3.11+, LlamaIndex, OpenAI LlamaIndex integration, pyzotero, pytest, uv, standard-library `tomllib`.

## Global Constraints

- The only accepted non-secret config file is `autopaper.toml` in the current working directory.
- The only accepted secrets file is `secrets.toml` in the current working directory.
- There is no `--config` flag and no secrets-path CLI flag.
- `autopaper.toml` contains no secrets.
- `secrets.toml` must be ignored by git.
- The first version indexes Zotero metadata, abstracts, and notes only.
- The collection scope is mandatory; v1 must not index an entire Zotero library.
- `chat` must not silently sync; it must report a missing index and tell the user to run `sync`.
- Tests must not call live Zotero or OpenAI APIs.

---

## File Structure

- Create `src/autopaper_agent/config.py`: typed config/secrets loading and validation.
- Create `src/autopaper_agent/documents.py`: pure Zotero item/note to LlamaIndex document conversion.
- Create `src/autopaper_agent/zotero_client.py`: pyzotero client creation and collection retrieval.
- Create `src/autopaper_agent/indexing.py`: index build, persist, and load.
- Create `src/autopaper_agent/chat.py`: interactive markdown chat loop over a loaded index.
- Modify `src/autopaper_agent/main.py`: argparse subcommands and orchestration only.
- Modify `pyproject.toml`: add `pyzotero` and `pytest`.
- Create `.gitignore`: ignore `secrets.toml` and `.autopaper/`.
- Create `autopaper.example.toml` and `secrets.example.toml`: copyable examples without real secrets.
- Modify `README.md`: document setup, config files, sync, and chat.
- Create tests under `tests/`.

---

### Task 1: Config And Secrets Loading

**Files:**
- Create: `src/autopaper_agent/config.py`
- Modify: `pyproject.toml`
- Create: `tests/test_config.py`

**Interfaces:**
- Produces: `CONFIG_FILE = "autopaper.toml"`
- Produces: `SECRETS_FILE = "secrets.toml"`
- Produces: `class ConfigError(Exception)`
- Produces: `@dataclass(frozen=True) class ZoteroConfig`
- Produces: `@dataclass(frozen=True) class IndexConfig`
- Produces: `@dataclass(frozen=True) class LLMConfig`
- Produces: `@dataclass(frozen=True) class ZoteroSecrets`
- Produces: `@dataclass(frozen=True) class OpenAISecrets`
- Produces: `@dataclass(frozen=True) class AppSettings`
- Produces: `def load_settings(cwd: Path | None = None) -> AppSettings`

- [ ] **Step 1: Add test dependency**

Modify `pyproject.toml` dependencies to include pytest:

```toml
"pytest>=8.0.0",
```

Run: `uv sync`

- [ ] **Step 2: Write failing config tests**

Create `tests/test_config.py`:

```python
from pathlib import Path

import pytest

from autopaper_agent.config import ConfigError, load_settings


def write(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")


def test_load_settings_reads_fixed_autopaper_and_secrets_files(tmp_path):
    write(
        tmp_path / "autopaper.toml",
        """
        [zotero]
        library_id = "123456"
        library_type = "user"
        local = true
        collection_key = "ABCDEF"

        [index]
        persist_dir = ".autopaper/index"

        [llm]
        model = "gpt-4o-mini"
        """,
    )
    write(
        tmp_path / "secrets.toml",
        """
        [zotero]
        api_key = "zotero-secret"

        [openai]
        api_key = "openai-secret"
        """,
    )

    settings = load_settings(tmp_path)

    assert settings.zotero.library_id == "123456"
    assert settings.zotero.library_type == "user"
    assert settings.zotero.local is True
    assert settings.zotero.collection_key == "ABCDEF"
    assert settings.index.persist_dir == tmp_path / ".autopaper/index"
    assert settings.llm.model == "gpt-4o-mini"
    assert settings.zotero_secrets.api_key == "zotero-secret"
    assert settings.openai_secrets.api_key == "openai-secret"


def test_load_settings_rejects_missing_autopaper_toml(tmp_path):
    write(
        tmp_path / "secrets.toml",
        """
        [zotero]
        api_key = "zotero-secret"
        [openai]
        api_key = "openai-secret"
        """,
    )

    with pytest.raises(ConfigError, match="Missing autopaper.toml"):
        load_settings(tmp_path)


def test_load_settings_rejects_missing_secret(tmp_path):
    write(
        tmp_path / "autopaper.toml",
        """
        [zotero]
        library_id = "123456"
        library_type = "user"
        local = true
        collection_key = "ABCDEF"
        """,
    )
    write(
        tmp_path / "secrets.toml",
        """
        [zotero]
        api_key = "zotero-secret"
        """,
    )

    with pytest.raises(ConfigError, match="openai.api_key"):
        load_settings(tmp_path)


def test_load_settings_rejects_unsupported_library_type(tmp_path):
    write(
        tmp_path / "autopaper.toml",
        """
        [zotero]
        library_id = "123456"
        library_type = "team"
        local = true
        collection_key = "ABCDEF"
        """,
    )
    write(
        tmp_path / "secrets.toml",
        """
        [zotero]
        api_key = "zotero-secret"
        [openai]
        api_key = "openai-secret"
        """,
    )

    with pytest.raises(ConfigError, match="library_type"):
        load_settings(tmp_path)
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `uv run pytest tests/test_config.py -v`

Expected: FAIL because `autopaper_agent.config` does not exist.

- [ ] **Step 4: Implement config loading**

Create `src/autopaper_agent/config.py`:

```python
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any
import tomllib

CONFIG_FILE = "autopaper.toml"
SECRETS_FILE = "secrets.toml"


class ConfigError(Exception):
    """Raised when local configuration is missing or invalid."""


@dataclass(frozen=True)
class ZoteroConfig:
    library_id: str
    library_type: str
    local: bool
    collection_key: str


@dataclass(frozen=True)
class IndexConfig:
    persist_dir: Path


@dataclass(frozen=True)
class LLMConfig:
    model: str


@dataclass(frozen=True)
class ZoteroSecrets:
    api_key: str


@dataclass(frozen=True)
class OpenAISecrets:
    api_key: str


@dataclass(frozen=True)
class AppSettings:
    zotero: ZoteroConfig
    index: IndexConfig
    llm: LLMConfig
    zotero_secrets: ZoteroSecrets
    openai_secrets: OpenAISecrets


def load_settings(cwd: Path | None = None) -> AppSettings:
    root = (cwd or Path.cwd()).resolve()
    config = _read_toml(root / CONFIG_FILE, f"Missing {CONFIG_FILE}")
    secrets = _read_toml(root / SECRETS_FILE, f"Missing {SECRETS_FILE}")

    zotero = _table(config, "zotero")
    index = config.get("index", {})
    llm = config.get("llm", {})
    zotero_secrets = _table(secrets, "zotero")
    openai_secrets = _table(secrets, "openai")

    library_type = _required_str(zotero, "zotero.library_type")
    if library_type not in {"user", "group"}:
        raise ConfigError("zotero.library_type must be 'user' or 'group'")

    return AppSettings(
        zotero=ZoteroConfig(
            library_id=_required_str(zotero, "zotero.library_id"),
            library_type=library_type,
            local=_required_bool(zotero, "zotero.local"),
            collection_key=_required_str(zotero, "zotero.collection_key"),
        ),
        index=IndexConfig(
            persist_dir=root / str(index.get("persist_dir", ".autopaper/index")),
        ),
        llm=LLMConfig(model=str(llm.get("model", "gpt-4o-mini"))),
        zotero_secrets=ZoteroSecrets(
            api_key=_required_str(zotero_secrets, "zotero.api_key"),
        ),
        openai_secrets=OpenAISecrets(
            api_key=_required_str(openai_secrets, "openai.api_key"),
        ),
    )


def _read_toml(path: Path, missing_message: str) -> dict[str, Any]:
    if not path.exists():
        raise ConfigError(missing_message)
    try:
        with path.open("rb") as file:
            return tomllib.load(file)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"Invalid TOML in {path.name}: {exc}") from exc


def _table(data: dict[str, Any], name: str) -> dict[str, Any]:
    value = data.get(name)
    if not isinstance(value, dict):
        raise ConfigError(f"Missing [{name}] table")
    return value


def _required_str(data: dict[str, Any], key: str) -> str:
    value = data
    for part in key.split(".")[1:]:
        value = value.get(part) if isinstance(value, dict) else None
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"Missing required setting: {key}")
    return value.strip()


def _required_bool(data: dict[str, Any], key: str) -> bool:
    value = data
    for part in key.split(".")[1:]:
        value = value.get(part) if isinstance(value, dict) else None
    if not isinstance(value, bool):
        raise ConfigError(f"Missing required boolean setting: {key}")
    return value
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `uv run pytest tests/test_config.py -v`

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add pyproject.toml uv.lock src/autopaper_agent/config.py tests/test_config.py
git commit -m "Add fixed TOML settings loader"
```

---

### Task 2: Zotero Item To Document Conversion

**Files:**
- Create: `src/autopaper_agent/documents.py`
- Create: `tests/test_documents.py`

**Interfaces:**
- Consumes: LlamaIndex `Document`
- Produces: `def documents_from_items(items: list[dict], notes_by_parent: dict[str, list[dict]] | None = None) -> list[Document]`

- [ ] **Step 1: Write failing document conversion tests**

Create `tests/test_documents.py`:

```python
from autopaper_agent.documents import documents_from_items


def test_documents_from_items_includes_metadata_abstract_and_notes():
    items = [
        {
            "key": "ITEM1",
            "data": {
                "itemType": "journalArticle",
                "title": "A Useful Paper",
                "creators": [
                    {"creatorType": "author", "firstName": "Ada", "lastName": "Lovelace"},
                    {"creatorType": "author", "name": "Research Group"},
                ],
                "publicationTitle": "Journal of Useful Results",
                "date": "2024-03-15",
                "DOI": "10.1234/example",
                "url": "https://example.test/paper",
                "abstractNote": "This paper studies useful examples.",
            },
        }
    ]
    notes = {
        "ITEM1": [
            {
                "key": "NOTE1",
                "data": {
                    "itemType": "note",
                    "note": "<p>Important note about methodology.</p>",
                },
            }
        ]
    }

    docs = documents_from_items(items, notes)

    assert len(docs) == 1
    text = docs[0].text
    assert "# A Useful Paper" in text
    assert "Ada Lovelace; Research Group" in text
    assert "This paper studies useful examples." in text
    assert "Important note about methodology." in text
    assert docs[0].metadata["zotero_key"] == "ITEM1"
    assert docs[0].metadata["year"] == "2024"
    assert docs[0].metadata["doi"] == "10.1234/example"


def test_documents_from_items_skips_attachment_items():
    docs = documents_from_items(
        [
            {"key": "PDF1", "data": {"itemType": "attachment", "title": "paper.pdf"}},
            {"key": "ITEM2", "data": {"itemType": "book", "title": "A Book"}},
        ]
    )

    assert len(docs) == 1
    assert docs[0].metadata["zotero_key"] == "ITEM2"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_documents.py -v`

Expected: FAIL because `autopaper_agent.documents` does not exist.

- [ ] **Step 3: Implement document conversion**

Create `src/autopaper_agent/documents.py`:

```python
from __future__ import annotations

from html.parser import HTMLParser

from llama_index.core import Document


def documents_from_items(
    items: list[dict],
    notes_by_parent: dict[str, list[dict]] | None = None,
) -> list[Document]:
    notes_by_parent = notes_by_parent or {}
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
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_documents.py -v`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/autopaper_agent/documents.py tests/test_documents.py
git commit -m "Convert Zotero items to index documents"
```

---

### Task 3: Zotero Collection Retrieval

**Files:**
- Create: `src/autopaper_agent/zotero_client.py`
- Create: `tests/test_zotero_client.py`
- Modify: `pyproject.toml`

**Interfaces:**
- Consumes: `ZoteroConfig`, `ZoteroSecrets`
- Produces: `class ZoteroFetchError(Exception)`
- Produces: `def build_zotero_client(config: ZoteroConfig, secrets: ZoteroSecrets)`
- Produces: `def fetch_collection_items(client, collection_key: str) -> tuple[list[dict], dict[str, list[dict]]]`

- [ ] **Step 1: Add pyzotero dependency**

Modify `pyproject.toml` dependencies:

```toml
"pyzotero>=1.6.0",
```

Run: `uv sync`

- [ ] **Step 2: Write failing retrieval tests**

Create `tests/test_zotero_client.py`:

```python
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

    items, notes_by_parent = fetch_collection_items(client, "ABCDEF")

    assert items[0]["key"] == "ITEM1"
    assert notes_by_parent["ITEM1"][0]["key"] == "NOTE1"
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
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `uv run pytest tests/test_zotero_client.py -v`

Expected: FAIL because `autopaper_agent.zotero_client` does not exist.

- [ ] **Step 4: Implement Zotero client functions**

Create `src/autopaper_agent/zotero_client.py`:

```python
from __future__ import annotations

from pyzotero import zotero

from autopaper_agent.config import ZoteroConfig, ZoteroSecrets


class ZoteroFetchError(Exception):
    """Raised when Zotero data cannot be retrieved."""


def build_zotero_client(config: ZoteroConfig, secrets: ZoteroSecrets):
    return zotero.Zotero(
        config.library_id,
        config.library_type,
        secrets.api_key,
        local=config.local,
    )


def fetch_collection_items(client, collection_key: str) -> tuple[list[dict], dict[str, list[dict]]]:
    try:
        items = client.collection_items(collection_key)
        notes_by_parent: dict[str, list[dict]] = {}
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
            if notes:
                notes_by_parent[key] = notes
        return items, notes_by_parent
    except Exception as exc:
        raise ZoteroFetchError(f"Failed to fetch Zotero collection {collection_key}: {exc}") from exc
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `uv run pytest tests/test_zotero_client.py -v`

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add pyproject.toml uv.lock src/autopaper_agent/zotero_client.py tests/test_zotero_client.py
git commit -m "Fetch collection-scoped Zotero items"
```

---

### Task 4: Index Build And Load

**Files:**
- Create: `src/autopaper_agent/indexing.py`
- Create: `tests/test_indexing.py`

**Interfaces:**
- Consumes: `IndexConfig`
- Produces: `class IndexError(Exception)`
- Produces: `def ensure_documents(documents: list[Document]) -> None`
- Produces: `def build_and_persist_index(documents: list[Document], persist_dir: Path) -> None`
- Produces: `def load_persisted_index(persist_dir: Path)`

- [ ] **Step 1: Write failing index tests**

Create `tests/test_indexing.py`:

```python
from pathlib import Path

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
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_indexing.py -v`

Expected: FAIL because `autopaper_agent.indexing` does not exist.

- [ ] **Step 3: Implement index helpers**

Create `src/autopaper_agent/indexing.py`:

```python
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
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_indexing.py -v`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/autopaper_agent/indexing.py tests/test_indexing.py
git commit -m "Add persisted paper index helpers"
```

---

### Task 5: Interactive Chat Loop

**Files:**
- Create: `src/autopaper_agent/chat.py`
- Create: `tests/test_chat.py`

**Interfaces:**
- Consumes: loaded LlamaIndex index with `.as_chat_engine(...)`
- Produces: `SYSTEM_PROMPT: str`
- Produces: `def answer_query(index, question: str) -> str`
- Produces: `def run_chat_loop(index, input_func=input, output_func=print) -> None`

- [ ] **Step 1: Write failing chat tests**

Create `tests/test_chat.py`:

```python
from autopaper_agent.chat import SYSTEM_PROMPT, answer_query, run_chat_loop


class FakeQueryEngine:
    def __init__(self):
        self.questions = []

    def chat(self, question):
        self.questions.append(question)
        return "## Answer\n\nA markdown answer."


class FakeIndex:
    def __init__(self):
        self.engine = FakeQueryEngine()
        self.kwargs = None

    def as_chat_engine(self, **kwargs):
        self.kwargs = kwargs
        return self.engine


def test_answer_query_uses_markdown_system_prompt():
    index = FakeIndex()

    answer = answer_query(index, "What did the papers study?")

    assert answer == "## Answer\n\nA markdown answer."
    assert index.engine.questions == ["What did the papers study?"]
    assert "markdown" in SYSTEM_PROMPT.lower()
    assert "indexed Zotero content" in SYSTEM_PROMPT


def test_run_chat_loop_exits_on_quit():
    index = FakeIndex()
    inputs = iter(["What is known?", "quit"])
    outputs = []

    run_chat_loop(index, input_func=lambda _: next(inputs), output_func=outputs.append)

    assert any("A markdown answer" in output for output in outputs)
    assert index.engine.questions == ["What is known?"]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_chat.py -v`

Expected: FAIL because `autopaper_agent.chat` does not exist.

- [ ] **Step 3: Implement chat loop**

Create `src/autopaper_agent/chat.py`:

```python
from __future__ import annotations

SYSTEM_PROMPT = (
    "You are an ask-your-papers research assistant. Answer only from indexed Zotero content "
    "where possible. If the collection does not contain enough evidence, say so clearly. "
    "Format answers in markdown. Cite paper titles or Zotero item identifiers when relevant."
)


def answer_query(index, question: str) -> str:
    engine = index.as_chat_engine(
        chat_mode="context",
        similarity_top_k=5,
        system_prompt=SYSTEM_PROMPT,
    )
    return str(engine.chat(question))


def run_chat_loop(index, input_func=input, output_func=print) -> None:
    output_func("Ask your papers. Type 'exit' or 'quit' to leave.")
    while True:
        try:
            question = input_func("> ").strip()
        except EOFError:
            output_func("")
            return
        if question.lower() in {"exit", "quit"}:
            return
        if not question:
            continue
        output_func(answer_query(index, question))
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_chat.py -v`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/autopaper_agent/chat.py tests/test_chat.py
git commit -m "Add interactive paper chat loop"
```

---

### Task 6: CLI Orchestration

**Files:**
- Modify: `src/autopaper_agent/main.py`
- Create: `tests/test_main.py`

**Interfaces:**
- Consumes: `load_settings()`
- Consumes: `build_zotero_client(config.zotero, settings.zotero_secrets)`
- Consumes: `fetch_collection_items(client, settings.zotero.collection_key)`
- Consumes: `documents_from_items(items, notes_by_parent)`
- Consumes: `build_and_persist_index(documents, settings.index.persist_dir)`
- Consumes: `load_persisted_index(settings.index.persist_dir)`
- Consumes: `run_chat_loop(index)`
- Produces: `def parse_args(argv: list[str] | None = None) -> argparse.Namespace`
- Produces: `def configure_llm(settings) -> None`
- Produces: `def run_sync() -> None`
- Produces: `def run_chat() -> None`
- Produces: `def cli(argv: list[str] | None = None) -> None`

- [ ] **Step 1: Write failing CLI tests**

Create `tests/test_main.py`:

```python
import pytest

from autopaper_agent import main


def test_parse_args_has_sync_and_no_config_flag():
    args = main.parse_args(["sync"])

    assert args.command == "sync"

    with pytest.raises(SystemExit):
        main.parse_args(["sync", "--config", "other.toml"])


def test_cli_sync_orchestrates_modules(monkeypatch):
    calls = []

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
    monkeypatch.setattr(main, "configure_llm", lambda loaded_settings: calls.append(("llm", loaded_settings.llm.model)))
    monkeypatch.setattr(main, "build_zotero_client", lambda config, secrets: "client")
    monkeypatch.setattr(main, "fetch_collection_items", lambda client, key: ([{"key": "ITEM1", "data": {"title": "Paper"}}], {}))
    monkeypatch.setattr(main, "documents_from_items", lambda items, notes: ["doc"])
    monkeypatch.setattr(main, "build_and_persist_index", lambda docs, path: calls.append(("index", docs, path)))

    main.cli(["sync"])

    assert calls == [("llm", "gpt-4o-mini"), ("index", ["doc"], "index-dir")]


def test_cli_chat_loads_index_and_runs_loop(monkeypatch):
    calls = []

    settings = type(
        "Settings",
        (),
        {
            "index": type("Index", (), {"persist_dir": "index-dir"})(),
            "llm": type("LLM", (), {"model": "gpt-4o-mini"})(),
            "openai_secrets": type("OpenAISecrets", (), {"api_key": "openai-secret"})(),
        },
    )()

    monkeypatch.setattr(main, "load_settings", lambda: settings)
    monkeypatch.setattr(main, "configure_llm", lambda loaded_settings: calls.append(("llm", loaded_settings.llm.model)))
    monkeypatch.setattr(main, "load_persisted_index", lambda path: "index")
    monkeypatch.setattr(main, "run_chat_loop", lambda index: calls.append(("chat", index)))

    main.cli(["chat"])

    assert calls == [("llm", "gpt-4o-mini"), ("chat", "index")]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_main.py -v`

Expected: FAIL because `parse_args` does not support subcommands and/or imported names are missing.

- [ ] **Step 3: Implement CLI**

Replace `src/autopaper_agent/main.py` with:

```python
from __future__ import annotations

import argparse
import sys

from llama_index.core import Settings
from llama_index.llms.openai import OpenAI

from autopaper_agent.chat import run_chat_loop
from autopaper_agent.config import AppSettings, ConfigError, load_settings
from autopaper_agent.documents import documents_from_items
from autopaper_agent.indexing import IndexError, build_and_persist_index, load_persisted_index
from autopaper_agent.zotero_client import (
    ZoteroFetchError,
    build_zotero_client,
    fetch_collection_items,
)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Ask questions about a Zotero paper collection.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("sync", help="Fetch the configured Zotero collection and build the local index.")
    subparsers.add_parser("chat", help="Chat with the previously synced local paper index.")
    return parser.parse_args(argv)


def configure_llm(settings: AppSettings) -> None:
    Settings.llm = OpenAI(
        model=settings.llm.model,
        api_key=settings.openai_secrets.api_key,
    )


def run_sync() -> None:
    settings = load_settings()
    configure_llm(settings)
    client = build_zotero_client(settings.zotero, settings.zotero_secrets)
    items, notes_by_parent = fetch_collection_items(client, settings.zotero.collection_key)
    documents = documents_from_items(items, notes_by_parent)
    build_and_persist_index(documents, settings.index.persist_dir)
    print(f"Synced {len(documents)} Zotero items to {settings.index.persist_dir}")


def run_chat() -> None:
    settings = load_settings()
    configure_llm(settings)
    index = load_persisted_index(settings.index.persist_dir)
    run_chat_loop(index)


def cli(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    try:
        if args.command == "sync":
            run_sync()
        elif args.command == "chat":
            run_chat()
    except (ConfigError, IndexError, ZoteroFetchError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_main.py -v`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/autopaper_agent/main.py tests/test_main.py
git commit -m "Wire sync and chat CLI commands"
```

---

### Task 7: Examples, Git Ignore, README, And Full Verification

**Files:**
- Create: `.gitignore`
- Create: `autopaper.example.toml`
- Create: `secrets.example.toml`
- Modify: `README.md`

**Interfaces:**
- Consumes: final CLI commands `sync` and `chat`

- [ ] **Step 1: Write/update project files**

Create `.gitignore`:

```gitignore
.autopaper/
.venv/
__pycache__/
*.pyc
secrets.toml
```

Create `autopaper.example.toml`:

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

Create `secrets.example.toml`:

```toml
[zotero]
api_key = "replace-with-zotero-api-key"

[openai]
api_key = "replace-with-openai-api-key"
```

Replace `README.md` with:

```markdown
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

Build the local index from the configured Zotero collection:

```bash
uv run autopaper-agent sync
```

Start the interactive chatbot:

```bash
uv run autopaper-agent chat
```

Type `exit` or `quit` to leave the chat.

## Scope

The first version indexes Zotero metadata, abstracts, and notes. It does not ingest PDF attachments.
```

- [ ] **Step 2: Run full test suite**

Run: `uv run pytest -v`

Expected: PASS.

- [ ] **Step 3: Run CLI help smoke test**

Run: `uv run autopaper-agent --help`

Expected: command help lists `sync` and `chat`, and does not list `--config`.

- [ ] **Step 4: Run sync missing-config smoke test in a temp directory**

Run:

```bash
tmpdir="$(mktemp -d)"
(cd "$tmpdir" && uv run --project /home/hermes/projects/autopaper autopaper-agent sync)
```

Expected: exits non-zero and prints `Missing autopaper.toml`.

- [ ] **Step 5: Commit**

```bash
git add .gitignore autopaper.example.toml secrets.example.toml README.md
git commit -m "Document Zotero paper agent workflow"
```

---

## Final Verification

- [ ] Run `uv run pytest -v`
- [ ] Run `uv run autopaper-agent --help`
- [ ] Run `git status --short`
- [ ] Confirm `secrets.toml` is ignored by running `git check-ignore secrets.toml`
- [ ] Summarize commits and any live API behavior not exercised by tests.
