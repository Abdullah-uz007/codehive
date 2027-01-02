import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace

import pytest
from langchain_core.messages import AIMessage

from agents.llm import LLM, AgentError, parse_json
from orchestration.controller import CodeHiveController


def llm_with(*texts):
    """The real LLM class, with prepared replies instead of the network."""
    llm = LLM(model="test-model")
    llm.prompts = []
    replies = iter(texts)

    def invoke(messages):
        llm.prompts.append(messages[0].content)
        usage = {"input_tokens": 10, "output_tokens": 3, "total_tokens": 13}
        return AIMessage(content=next(replies), usage_metadata=usage)

    llm._client = SimpleNamespace(invoke=invoke)
    return llm


def test_code_fences_inside_generated_files_survive():
    answer = '```json\n{"files": [{"name": "README.md", "code": "```bash\\npython main.py\\n```"}]}\n```'
    assert parse_json(answer)["files"][0]["code"] == "```bash\npython main.py\n```"


def test_json_that_is_not_an_object_is_rejected():
    with pytest.raises(ValueError):
        parse_json("[1, 2]")


def test_bad_json_is_retried_and_every_call_is_counted():
    llm = llm_with("not json", '{"ok": true}')
    assert llm.ask_json("planner", "Say {word}", word="hi") == {"ok": True}
    assert llm.usage() == {
        "model": "test-model", "calls": 2, "input_tokens": 20, "output_tokens": 6,
    }


def test_repeated_bad_json_names_the_agent():
    with pytest.raises(AgentError, match="coder"):
        llm_with("nope", "nope").ask_json("coder", "Hi")


def test_an_answer_that_never_ends_is_cut_off_and_explained(monkeypatch):
    """The real client talks to a local stand-in for OpenAI, because it has its own error for this."""
    asked = []

    class StuckModel(BaseHTTPRequestHandler):
        def do_POST(self):
            asked.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            message = {"role": "assistant", "content": '{"files": [], "example_run": {"stdin": "AAAAAAAA'}
            body = json.dumps({
                "id": "1", "object": "chat.completion", "created": 1, "model": "some-model",
                "choices": [{"index": 0, "finish_reason": "length", "message": message}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 12_000, "total_tokens": 12_010},
            }).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), StuckModel)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("OPENAI_API_KEY", "test-value-not-a-key")
    monkeypatch.setenv("OPENAI_BASE_URL", f"http://127.0.0.1:{server.server_port}/v1")
    llm = LLM(model="some-model")
    try:
        with pytest.raises(AgentError, match="coder.*longer than 12,000 tokens"):
            llm.ask_json("coder", "Hi")
    finally:
        server.shutdown()
    assert [request["max_completion_tokens"] for request in asked] == [12_000, 12_000]
    assert llm.usage() == {
        "model": "some-model", "calls": 2, "input_tokens": 20, "output_tokens": 24_000,
    }


def test_a_missing_key_gives_a_clear_error(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(AgentError, match="OPENAI_API_KEY"):
        LLM().ask_json("planner", "Hi")


def test_every_prompt_can_be_filled_in(tmp_path):
    """Requests and code are full of braces, which must not be read as placeholders."""
    request = 'Replace {{name}} and print {"a": 1}'
    code = json.dumps({"files": [{"name": "main.py", "code": "print({1: 2})"}]})
    fixed = json.dumps({"files": [{"name": "main.py", "code": "print({3: 4})"}]})
    tests = json.dumps({"tests": [{"name": "t", "steps": [{"stdout": "{right}"}]}]})
    better = json.dumps({"files": [{"name": "main.py", "code": "print({5: 6})"}]})
    llm = llm_with('{"steps": ["x"]}', "{}", '{"files": []}', code, fixed, tests, better)
    step = {"exit_code": 1, "timed_out": False, "stdout": "", "stderr": "KeyError: '{x}'"}
    good = step | {"exit_code": 0}
    runs = iter([
        [[step]], [[good]], [[good], [good | {"stdout": "{wrong}"}]], [[good], [good | {"stdout": "{right}"}]],
    ])
    sandbox = SimpleNamespace(timeout=5, check=lambda: None, run=lambda *a: next(runs))
    controller = CodeHiveController(tmp_path, llm=llm, sandbox=sandbox, verbose=False)
    result = controller.run(request, strategy="agents")
    assert result["execution"]["status"] == "passed"
    assert len(llm.prompts) == 7
    assert all(request in prompt and "JSON" in prompt for prompt in llm.prompts)
    assert "KeyError: '{x}'" in llm.prompts[4] and "print({1: 2})" in llm.prompts[4]
    assert "print(" not in llm.prompts[5]  # the tester doesn't see the program
    assert "{right}" in llm.prompts[6] and "{wrong}" in llm.prompts[6]


@pytest.mark.parametrize("reasoning, sent", [("low", {"reasoning_effort": "low"}), ("", {})])
def test_what_is_sent_to_openai(monkeypatch, reasoning, sent):
    monkeypatch.setenv("OPENAI_API_KEY", "test-value-not-a-key")
    client = LLM(model="some-model", reasoning=reasoning)._get_client()
    payload = client._get_request_payload([("user", "hi")])
    assert payload.pop("messages") == [{"role": "user", "content": "hi"}]
    payload.pop("stream", None)
    assert payload == {
        "model": "some-model", "response_format": {"type": "json_object"},
        "max_completion_tokens": 12_000, **sent,
    }
