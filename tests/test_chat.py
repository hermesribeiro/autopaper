from autopaper_agent.chat import SYSTEM_PROMPT, answer_query, create_chat_engine, run_chat_loop


class FakeNode:
    def __init__(self, metadata):
        self.metadata = metadata


class FakeSourceNode:
    def __init__(self, metadata):
        self.node = FakeNode(metadata)


class FakeChatResponse:
    def __init__(self, text, source_nodes=None):
        self.text = text
        self.source_nodes = source_nodes or []

    def __str__(self):
        return self.text


class FakeQueryEngine:
    def __init__(self):
        self.questions = []
        self.chat_kwargs = []

    def chat(self, question, **kwargs):
        self.questions.append(question)
        self.chat_kwargs.append(kwargs)
        return FakeChatResponse(
            "## Answer\n\nA markdown answer.",
            [
                FakeSourceNode({"title": "First Retrieved Paper"}),
                FakeSourceNode({"title": "Second Retrieved Paper"}),
                FakeSourceNode({"title": "First Retrieved Paper"}),
            ],
        )


class FakeIndex:
    def __init__(self):
        self.engine = FakeQueryEngine()
        self.kwargs = None
        self.as_chat_engine_calls = 0

    def as_chat_engine(self, **kwargs):
        self.as_chat_engine_calls += 1
        self.kwargs = kwargs
        return self.engine


def test_create_chat_engine_uses_context_mode_prompt_and_memory():
    index = FakeIndex()

    engine = create_chat_engine(index)

    assert engine is index.engine
    assert index.kwargs["chat_mode"] == "context"
    assert index.kwargs["similarity_top_k"] == 5
    assert index.kwargs["system_prompt"] == SYSTEM_PROMPT
    assert index.kwargs["memory"] is not None
    assert "markdown" in SYSTEM_PROMPT.lower()
    assert "indexed Zotero content" in SYSTEM_PROMPT


def test_answer_query_uses_existing_chat_engine():
    engine = FakeQueryEngine()

    answer = answer_query(engine, "What did the papers study?")

    assert answer.text == "## Answer\n\nA markdown answer."
    assert answer.retrieved_titles == ["First Retrieved Paper", "Second Retrieved Paper"]
    assert engine.questions == ["What did the papers study?"]
    assert engine.chat_kwargs == [{}]


def test_answer_query_reports_none_when_titles_are_unavailable():
    class NoSourceEngine:
        def chat(self, question, **kwargs):
            return FakeChatResponse("No sources.")

    answer = answer_query(NoSourceEngine(), "What is known?")

    assert answer.text == "No sources."
    assert answer.retrieved_titles == []


def test_run_chat_loop_exits_on_quit():
    index = FakeIndex()
    inputs = iter(["What is known?", "quit"])
    outputs = []

    run_chat_loop(index, input_func=lambda _: next(inputs), output_func=outputs.append)

    assert any("A markdown answer" in output for output in outputs)
    assert outputs.index("Retrieved documents:") < outputs.index("## Answer\n\nA markdown answer.")
    assert "- First Retrieved Paper" in outputs
    assert "- Second Retrieved Paper" in outputs
    assert index.engine.questions == ["What is known?"]


def test_run_chat_loop_reuses_one_memory_backed_chat_engine():
    index = FakeIndex()
    inputs = iter(["First question?", "Second question?", "quit"])
    outputs = []

    run_chat_loop(index, input_func=lambda _: next(inputs), output_func=outputs.append)

    assert index.engine.questions == ["First question?", "Second question?"]
    assert index.engine.chat_kwargs == [{}, {}]
    assert index.as_chat_engine_calls == 1
    assert index.kwargs["memory"] is not None


def test_run_chat_loop_reports_when_no_retrieved_titles():
    class NoSourceEngine:
        def __init__(self):
            self.questions = []

        def chat(self, question, **kwargs):
            self.questions.append(question)
            return FakeChatResponse("No sources.")

    class NoSourceIndex:
        def __init__(self):
            self.engine = NoSourceEngine()

        def as_chat_engine(self, **kwargs):
            return self.engine

    index = NoSourceIndex()
    inputs = iter(["What is known?", "quit"])
    outputs = []

    run_chat_loop(index, input_func=lambda _: next(inputs), output_func=outputs.append)

    assert "Retrieved documents: none reported" in outputs
    assert outputs.index("Retrieved documents: none reported") < outputs.index("No sources.")
