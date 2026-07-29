import pytest
from llama_index.core import Settings

from autopaper_agent import main


def test_configure_llm_sets_embedding_model_api_key(monkeypatch):
    settings = type(
        "SettingsFixture",
        (),
        {
            "llm": type("LLM", (), {"model": "gpt-4o-mini"})(),
            "openai_secrets": type("OpenAISecrets", (), {"api_key": "openai-secret"})(),
        },
    )()

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    previous_llm = Settings._llm
    previous_embed_model = Settings._embed_model
    try:
        main.configure_llm(settings)

        assert Settings.embed_model.api_key == "openai-secret"
    finally:
        Settings._llm = previous_llm
        Settings._embed_model = previous_embed_model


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
    monkeypatch.setattr(
        main,
        "configure_llm",
        lambda loaded_settings: calls.append(("llm", loaded_settings.llm.model)),
    )
    monkeypatch.setattr(main, "build_zotero_client", lambda config, secrets: "client")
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
    monkeypatch.setattr(
        main,
        "build_and_persist_index",
        lambda docs, path: calls.append(("index", docs, path)),
    )

    main.cli(["sync"])

    assert calls == [
        ("llm", "gpt-4o-mini"),
        ("index", [("doc", {"ITEM1": ["pdf text"]})], "index-dir"),
    ]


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
    monkeypatch.setattr(
        main,
        "configure_llm",
        lambda loaded_settings: calls.append(("llm", loaded_settings.llm.model)),
    )
    monkeypatch.setattr(main, "load_persisted_index", lambda path: "index")
    monkeypatch.setattr(main, "run_chat_loop", lambda index: calls.append(("chat", index)))

    main.cli(["chat"])

    assert calls == [("llm", "gpt-4o-mini"), ("chat", "index")]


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
    monkeypatch.setattr(
        main,
        "fetch_collection_items",
        lambda client, key: ([{"key": "ITEM1", "data": {"title": "Paper"}}], {}, {}),
    )
    monkeypatch.setattr(main, "extract_pdf_texts", lambda client, pdfs, warn: {})
    monkeypatch.setattr(
        main,
        "documents_from_items",
        lambda items, notes, pdf_texts_by_parent=None: ["doc"],
    )
    monkeypatch.setattr(main, "build_and_persist_index", lambda docs, path: None)

    main.cli(["sync"])

    output = capsys.readouterr().out
    assert "PDF attachments were checked" in output
