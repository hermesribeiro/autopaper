# autopaper-agent

Starter Python project for building a LlamaIndex agent with `uv`.

## Setup

```bash
uv sync
cp .env.example .env
```

Add your OpenAI API key to `.env`:

```bash
OPENAI_API_KEY=sk-...
```

## Run

```bash
uv run autopaper-agent "What is 20 + (2 * 4)?"
```

Or run the module directly:

```bash
uv run python -m autopaper_agent "What is 20 + (2 * 4)?"
```

