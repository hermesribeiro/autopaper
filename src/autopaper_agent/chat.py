"""Interactive chat over a persisted LlamaIndex paper index."""

from __future__ import annotations

from dataclasses import dataclass

from llama_index.core.memory import ChatMemoryBuffer

SYSTEM_PROMPT = (
    "You are an ask-your-papers research assistant. Answer only from indexed Zotero content "
    "where possible. If the collection does not contain enough evidence, say so clearly. "
    "Format answers in markdown. Cite paper titles or Zotero item identifiers when relevant."
)


@dataclass(frozen=True)
class ChatAnswer:
    """Answer text plus source document titles retrieved for the question."""

    text: str
    retrieved_titles: list[str]


def create_chat_engine(index, memory_token_limit: int = 1500):
    """Create a context chat engine with bounded conversation memory."""

    memory = ChatMemoryBuffer.from_defaults(token_limit=memory_token_limit)
    return index.as_chat_engine(
        chat_mode="context",
        similarity_top_k=5,
        memory=memory,
        system_prompt=SYSTEM_PROMPT,
    )


def answer_query(engine, question: str) -> ChatAnswer:
    """Ask one question and collect answer text with retrieved document titles."""

    response = engine.chat(question)
    return ChatAnswer(text=str(response), retrieved_titles=_retrieved_titles(response))


def run_chat_loop(index, input_func=input, output_func=print) -> None:
    """Run the terminal chat loop until the user exits or sends EOF."""

    output_func("Ask your papers. Type 'exit' or 'quit' to leave.")
    engine = create_chat_engine(index)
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
        answer = answer_query(engine, question)
        # Keep source visibility outside the model answer so users can audit retrieval.
        if answer.retrieved_titles:
            output_func("Retrieved documents:")
            for title in answer.retrieved_titles:
                output_func(f"- {title}")
        else:
            output_func("Retrieved documents: none reported")
        output_func(answer.text)


def _retrieved_titles(response) -> list[str]:
    """Return unique document titles from a LlamaIndex chat response."""

    titles: list[str] = []
    seen: set[str] = set()
    for source_node in getattr(response, "source_nodes", []) or []:
        metadata = _source_metadata(source_node)
        title = str(metadata.get("title") or metadata.get("zotero_key") or "").strip()
        if title and title not in seen:
            titles.append(title)
            seen.add(title)
    return titles


def _source_metadata(source_node) -> dict:
    """Extract metadata from the source-node shapes returned by LlamaIndex."""

    node = getattr(source_node, "node", None)
    metadata = getattr(node, "metadata", None) if node is not None else None
    if metadata is None:
        metadata = getattr(source_node, "metadata", None)
    return metadata if isinstance(metadata, dict) else {}
