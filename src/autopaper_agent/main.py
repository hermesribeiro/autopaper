"""Command-line entrypoint for syncing and chatting with Zotero papers."""

from __future__ import annotations

import argparse
import sys

from llama_index.core import Settings
from llama_index.embeddings.openai import OpenAIEmbedding
from llama_index.llms.openai import OpenAI

from autopaper_agent.chat import run_chat_loop
from autopaper_agent.config import AppSettings, ConfigError, load_settings
from autopaper_agent.documents import documents_from_items
from autopaper_agent.indexing import (
    IndexError,
    build_and_persist_index,
    load_persisted_index,
)
from autopaper_agent.pdfs import extract_pdf_texts
from autopaper_agent.zotero_client import (
    ZoteroFetchError,
    build_zotero_client,
    fetch_collection_items,
)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments for sync and chat commands."""

    parser = argparse.ArgumentParser(description="Ask questions about a Zotero paper collection.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    sync_parser = subparsers.add_parser(
        "sync",
        help="Fetch the configured Zotero collection and build the local index.",
    )
    sync_parser.add_argument(
        "--verbose",
        action="store_true",
        help="Print progress while fetching Zotero data, extracting PDFs, and building the index.",
    )
    subparsers.add_parser("chat", help="Chat with the previously synced local paper index.")
    return parser.parse_args(argv)


def configure_llm(settings: AppSettings) -> None:
    """Configure global LlamaIndex LLM and embedding settings."""

    Settings.llm = OpenAI(
        model=settings.llm.model,
        api_key=settings.openai_secrets.api_key,
    )
    Settings.embed_model = OpenAIEmbedding(api_key=settings.openai_secrets.api_key)


def run_sync(verbose: bool = False) -> None:
    """Fetch Zotero data, extract PDFs, and rebuild the persisted paper index."""

    def progress(message: str) -> None:
        if verbose:
            print(message)

    progress("Loading settings")
    settings = load_settings()
    progress("Configuring LLM and embedding model")
    configure_llm(settings)
    progress("Connecting to Zotero")
    client = build_zotero_client(settings.zotero, settings.zotero_secrets)
    progress(f"Fetching Zotero collection {settings.zotero.collection_key}")
    items, notes_by_parent, pdfs_by_parent = fetch_collection_items(
        client,
        settings.zotero.collection_key,
    )
    note_count = sum(len(notes) for notes in notes_by_parent.values())
    pdf_count = sum(len(pdfs) for pdfs in pdfs_by_parent.values())
    progress(f"Fetched {len(items)} Zotero items, {note_count} notes, and {pdf_count} PDF attachments")
    progress("Extracting PDF text")
    pdf_texts_by_parent = extract_pdf_texts(
        client,
        pdfs_by_parent,
        warn=lambda message: print(f"Warning: {message}"),
    )
    extracted_pdf_count = sum(len(pdf_texts) for pdf_texts in pdf_texts_by_parent.values())
    progress(f"Extracted text from {extracted_pdf_count} PDF attachments")
    documents = documents_from_items(items, notes_by_parent, pdf_texts_by_parent)
    progress(f"Building index with {len(documents)} documents")
    build_and_persist_index(documents, settings.index.persist_dir)
    print(
        f"Synced {len(documents)} Zotero items to {settings.index.persist_dir}. "
        "PDF attachments were checked when present."
    )


def run_chat() -> None:
    """Load the persisted index and start the interactive chat loop."""

    settings = load_settings()
    configure_llm(settings)
    index = load_persisted_index(settings.index.persist_dir)
    run_chat_loop(index)


def cli(argv: list[str] | None = None) -> None:
    """Run the requested CLI command and report expected operational errors."""

    args = parse_args(argv)
    try:
        if args.command == "sync":
            run_sync(verbose=args.verbose)
        elif args.command == "chat":
            run_chat()
    except (ConfigError, IndexError, ZoteroFetchError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
