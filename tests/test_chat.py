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
