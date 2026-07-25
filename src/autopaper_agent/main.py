import argparse
import asyncio
import os

from dotenv import load_dotenv
from llama_index.core.agent.workflow import FunctionAgent
from llama_index.llms.openai import OpenAI


def multiply(a: float, b: float) -> float:
    """Multiply two numbers and return the product."""
    return a * b


def add(a: float, b: float) -> float:
    """Add two numbers and return the sum."""
    return a + b


def build_agent() -> FunctionAgent:
    """Create the default LlamaIndex function-calling agent."""
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    llm = OpenAI(model=model)

    return FunctionAgent(
        tools=[multiply, add],
        llm=llm,
        system_prompt=(
            "You are a helpful research and writing assistant. "
            "Use tools when they are relevant, and answer clearly."
        ),
    )


async def run_agent(prompt: str) -> str:
    agent = build_agent()
    response = await agent.run(user_msg=prompt)
    return str(response)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the Autopaper LlamaIndex agent.")
    parser.add_argument(
        "prompt",
        nargs="?",
        default="What is 20 + (2 * 4)?",
        help="Prompt to send to the agent.",
    )
    return parser.parse_args()


def cli() -> None:
    load_dotenv()
    args = parse_args()
    result = asyncio.run(run_agent(args.prompt))
    print(result)

