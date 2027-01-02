"""The pipeline's own logic, with a pretend model and a pretend sandbox."""
import pytest

from agents.llm import AgentError
from orchestration.controller import clean_name, merge_code
from orchestration.sandbox import SandboxUnavailable
from tests.conftest import project


def step(exit_code=0, timed_out=False, stderr=""):
    return {"exit_code": exit_code, "timed_out": timed_out, "stdout": "", "stderr": stderr}


class FakeSandbox:
    timeout = 5

    def __init__(self, *steps, unavailable=None):
        self.steps = list(steps)
        self.unavailable = unavailable

    def check(self):
        if self.unavailable:
            raise SandboxUnavailable(self.unavailable)

    def run(self, project_dir, entry, cases, mode="script"):
        return [[self.steps.pop(0)]]


def test_every_agent_sees_the_original_request(make_controller):
    controller = make_controller(
        FakeSandbox(step()),
        planner=[{"steps": []}], researcher=[{}], architect=[{}], coder=[project(main="x = 1")],
    )
    result = controller.run("print exactly 42", strategy="agents")
    assert [agent for agent, _ in controller.llm.asked] == [
        "planner", "researcher", "architect", "coder", "tester",
    ]
    assert all(values["request"] == "print exactly 42" for _, values in controller.llm.asked)
    assert result["execution"]["status"] == "passed"
    assert (controller.latest_dir / "main.py").read_text() == "x = 1"


def test_one_prompt_is_the_default_and_skips_the_planning_agents(make_controller):
    controller = make_controller(FakeSandbox(step()), coder=[project(main="x = 1")])
    controller.run("anything")
    assert [agent for agent, _ in controller.llm.asked] == ["coder", "tester"]


def test_a_partial_fix_keeps_the_other_files(make_controller):
    controller = make_controller(
        FakeSandbox(step(1, stderr="boom"), step()),
        coder=[project(main="import helper", helper="broken")],
        fixer=[project(helper="fixed")],
    )
    result = controller.run("anything", strategy="single")
    assert {f["name"]: f["code"] for f in result["code"]["files"]} == {
        "main.py": "import helper", "helper.py": "fixed",
    }
    assert result["execution"]["status"] == "passed"
    assert [a["status"] for a in result["fix_attempts"]] == ["passed"]


def test_fixing_stops_after_three_attempts(make_controller):
    controller = make_controller(
        FakeSandbox(*[step(1)] * 4),
        coder=[project(main="v0")],
        fixer=[project(main="v1"), project(main="v2"), project(main="v3"), project(main="v4")],
    )
    result = controller.run("anything", strategy="single")
    assert len(result["fix_attempts"]) == 3
    assert result["execution"]["status"] == "failed"


def test_fixing_stops_when_nothing_changes(make_controller):
    controller = make_controller(
        FakeSandbox(step(1)), coder=[project(main="v0")], fixer=[project(main="v0")]
    )
    result = controller.run("anything", strategy="single")
    assert [a["status"] for a in result["fix_attempts"]] == ["no change"]
    assert result["execution"]["status"] == "failed"


def test_a_fixer_error_uses_one_attempt_and_the_next_can_succeed(make_controller):
    controller = make_controller(
        FakeSandbox(step(1), step()),
        coder=[project(main="v0")], fixer=[AgentError("bad json"), project(main="v1")],
    )
    result = controller.run("anything", strategy="single")
    assert [a["status"] for a in result["fix_attempts"]] == ["fixer error", "passed"]


def test_a_missing_entry_file_is_a_failure_the_fixer_sees(make_controller):
    controller = make_controller(
        FakeSandbox(step()), coder=[project(helper="x = 1")], fixer=[project(main="import helper")]
    )
    result = controller.run("anything", strategy="single")
    assert "main.py is missing" in result["fix_attempts"][0]["input_error"]
    assert result["execution"]["status"] == "passed"


def test_without_docker_nothing_runs_and_nothing_is_called_passed(make_controller):
    controller = make_controller(
        FakeSandbox(unavailable="Docker isn't running."), coder=[project(main="x = 1")]
    )
    result = controller.run("anything", strategy="single")
    assert result["execution"]["status"] == "unchecked"
    assert result["fix_attempts"] == []


@pytest.mark.parametrize("name", [
    "../evil.py", "a/../../evil.py", "..\\evil.py", "/etc/passwd", "C:\\evil.py", "C:evil.py",
    "", ".", None,
])
def test_unsafe_file_names_are_rejected(name):
    with pytest.raises(ValueError):
        clean_name(name)


def test_the_same_file_under_two_spellings_is_one_file():
    code = merge_code({"files": []}, {"files": [{"name": "pkg/a.py", "code": "1"}]})
    code = merge_code(code, {"files": [{"name": ".\\pkg\\a.py", "code": "2"}]})
    assert code["files"] == [{"name": "pkg/a.py", "code": "2"}]
