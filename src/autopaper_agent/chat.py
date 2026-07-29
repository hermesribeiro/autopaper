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
