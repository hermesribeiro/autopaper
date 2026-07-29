from __future__ import annotations

from dataclasses import dataclass

from llama_index.core.base.llms.types import ChatMessage, MessageRole

SYSTEM_PROMPT = (
    "You are an ask-your-papers research assistant. Answer only from indexed Zotero content "
    "where possible. If the collection does not contain enough evidence, say so clearly. "
    "Format answers in markdown. Cite paper titles or Zotero item identifiers when relevant."
)


@dataclass(frozen=True)
class ChatAnswer:
    text: str
    retrieved_titles: list[str]


def answer_query(index, question: str, chat_history: list[ChatMessage] | None = None) -> ChatAnswer:
    engine = index.as_chat_engine(
        chat_mode="context",
        similarity_top_k=5,
        system_prompt=SYSTEM_PROMPT,
    )
    response = engine.chat(question, chat_history=chat_history or [])
    return ChatAnswer(text=str(response), retrieved_titles=_retrieved_titles(response))


def run_chat_loop(index, input_func=input, output_func=print) -> None:
    output_func("Ask your papers. Type 'exit' or 'quit' to leave.")
    chat_history: list[ChatMessage] = []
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
        answer = answer_query(index, question, chat_history=chat_history)
        if answer.retrieved_titles:
            output_func("Retrieved documents:")
            for title in answer.retrieved_titles:
                output_func(f"- {title}")
        else:
            output_func("Retrieved documents: none reported")
        output_func(answer.text)
        chat_history.extend(
            [
                ChatMessage(role=MessageRole.USER, content=question),
                ChatMessage(role=MessageRole.ASSISTANT, content=answer.text),
            ]
        )


def _retrieved_titles(response) -> list[str]:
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
    node = getattr(source_node, "node", None)
    metadata = getattr(node, "metadata", None) if node is not None else None
    if metadata is None:
        metadata = getattr(source_node, "metadata", None)
    return metadata if isinstance(metadata, dict) else {}
