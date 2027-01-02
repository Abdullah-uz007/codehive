"""One shared way to call the model: JSON in, JSON out, with token counting."""
import json
import os
import threading

from dotenv import load_dotenv
from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI
from openai import LengthFinishReasonError

load_dotenv()

DEFAULT_MODEL = "gpt-6-luna"
DEFAULT_REASONING = "low"
MAX_TRIES = 2
MAX_ANSWER = 12_000  # tokens: about three times the longest normal answer, so only endless ones are cut off


class AgentError(RuntimeError):
    """An agent could not produce a usable answer."""


def parse_json(text):
    """Parse a JSON object, allowing one Markdown code fence around it.

    Only the outer fence is removed: generated READMEs contain fences of their own.
    """
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[-1]
        text = text.rstrip().removesuffix("```")
    value = json.loads(text)
    if not isinstance(value, dict):
        raise ValueError("expected a JSON object")
    return value


class LLM:
    """Calls the chat model and adds up the tokens used."""

    def __init__(self, model=None, reasoning=None):
        self.model = model or os.getenv("CODEHIVE_MODEL") or DEFAULT_MODEL
        if reasoning is None:
            reasoning = os.getenv("CODEHIVE_REASONING", DEFAULT_REASONING)
        self.reasoning = reasoning
        self.calls = 0
        self.input_tokens = 0
        self.output_tokens = 0
        self._client = None
        self._lock = threading.Lock()

    def _get_client(self):
        if self._client is None:
            if not os.getenv("OPENAI_API_KEY"):
                raise AgentError("OPENAI_API_KEY is not set. Copy .env.example to .env and add it.")
            options = {"reasoning_effort": self.reasoning} if self.reasoning else {}
            self._client = ChatOpenAI(
                model=self.model,
                timeout=120,
                max_retries=3,
                max_tokens=MAX_ANSWER,
                model_kwargs={"response_format": {"type": "json_object"}},
                **options,
            )
        return self._client

    def _count(self, input_tokens, output_tokens):
        with self._lock:
            self.calls += 1
            self.input_tokens += input_tokens
            self.output_tokens += output_tokens

    def ask_json(self, agent, template, **values):
        """Fill in the prompt, call the model and return its JSON object."""
        messages = ChatPromptTemplate.from_template(template).format_messages(
            **{k: v if isinstance(v, str) else json.dumps(v) for k, v in values.items()}
        )
        client = self._get_client()
        problem = None
        for _ in range(MAX_TRIES):
            try:
                response = client.invoke(messages)
            except LengthFinishReasonError as exc:
                used = exc.completion.usage
                self._count(used.prompt_tokens, used.completion_tokens)
                problem = f"the answer was longer than {MAX_ANSWER:,} tokens"
                continue
            usage = response.usage_metadata or {}
            self._count(usage.get("input_tokens", 0), usage.get("output_tokens", 0))
            try:
                return parse_json(str(response.text))
            except ValueError as exc:  # JSONDecodeError is a ValueError
                problem = exc
        raise AgentError(f"The {agent} returned invalid JSON {MAX_TRIES} times: {problem}")

    def usage(self):
        return {
            "model": self.model,
            "calls": self.calls,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
        }
