import os

import pytest

from orchestration.controller import CodeHiveController
from orchestration.sandbox import DockerSandbox, SandboxUnavailable


class FakeLLM:
    """Gives each agent's prepared answers in order, and remembers what it was asked."""

    def __init__(self, **answers):
        # Most tests aren't about the tester, so by default it writes no tests.
        answers = {"tester": [{"tests": []}], **answers}
        self.answers = {agent: list(items) for agent, items in answers.items()}
        self.asked = []

    def ask_json(self, agent, template, **values):
        self.asked.append((agent, values))
        answer = self.answers[agent].pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    def usage(self):
        return {"model": "fake", "calls": len(self.asked), "input_tokens": 0, "output_tokens": 0}


def project(args=(), stdin="", **files):
    """Build an agent answer. project(main="...") becomes a project with main.py."""
    return {
        "files": [{"name": f"{name}.py", "code": code} for name, code in files.items()],
        "example_run": {"args": list(args), "stdin": stdin},
    }


@pytest.fixture(scope="session")
def docker_sandbox():
    sandbox = DockerSandbox(timeout=5)
    try:
        sandbox.check()
    except SandboxUnavailable as exc:
        if os.getenv("CODEHIVE_REQUIRE_DOCKER"):
            pytest.fail(str(exc))
        pytest.skip(str(exc))
    return sandbox


@pytest.fixture
def make_controller(tmp_path):
    def make(sandbox, **answers):
        return CodeHiveController(
            tmp_path, llm=FakeLLM(**answers), sandbox=sandbox, verbose=False
        )

    return make
