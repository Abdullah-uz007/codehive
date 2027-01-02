"""Tests written by the tester agent: how they are used, and what happens when they are wrong."""
import json
from pathlib import Path

import pytest

from agents.llm import AgentError
from orchestration.controller import clean_tests, rejected_tests
from orchestration.sandbox import SandboxUnavailable
from tests.conftest import project


class TableSandbox:
    """Here a "program" is a JSON table from its first argument to what it prints.

    A program without an answer for its argument crashes.
    """

    timeout = 5

    def __init__(self):
        self.seen = []

    def check(self):
        pass

    def run(self, project_dir, entry, cases, mode="script"):
        table = json.loads((Path(project_dir) / entry).read_text())
        self.seen.append(cases)
        return [[self.answer(table, step["args"][0]) for step in case["steps"]] for case in cases]

    @staticmethod
    def answer(table, key):
        found = key in table
        return {"exit_code": 0 if found else 1, "timed_out": False, "stdout": table.get(key, ""),
                "stderr": "" if found else "crash"}


def program(**table):
    return project(main=json.dumps(table), args=["a"])


def expect(**table):
    return {"tests": [
        {"name": key, "steps": [{"args": [key], "working": "...", "stdout": value, "exit_code": 0}]}
        for key, value in table.items()
    ]}


def build(make_controller, coder, tester, *fixes, project_type="CLI Tool"):
    controller = make_controller(TableSandbox(), coder=[coder], tester=[tester], fixer=fixes)
    result = controller.run("the request", project_type, strategy="single")
    main = json.loads((controller.latest_dir / "main.py").read_text())
    return controller, result, main


def test_a_wrong_answer_is_found_and_corrected(make_controller):
    controller, result, main = build(
        make_controller, program(a="1", b="wrong"), expect(a="1", b="2"), program(a="1", b="2")
    )
    assert main == {"a": "1", "b": "2"}
    assert result["execution"]["status"] == "passed"
    assert [a["status"] for a in result["fix_attempts"]] == ["passed"]
    told = result["fix_attempts"][0]["input_error"]
    assert "Test 2: b" in told and "wrong" in told and "Test 1" not in told


def test_the_tester_only_gets_the_request_and_the_program_never_gets_the_answers(make_controller):
    controller, _, _ = build(make_controller, program(a="1"), expect(a="1"))
    values = next(values for agent, values in controller.llm.asked if agent == "tester")
    assert set(values) == {"request", "max_tests"}
    steps = [step for cases in controller.sandbox.seen for case in cases for step in case["steps"]]
    assert all(set(step) <= {"args", "stdin", "files"} for step in steps)


def test_a_rejected_test_leaves_the_program_alone(make_controller):
    verdict = {"verdicts": [{"test": 2, "working": "the request says 2", "wrong": "test"}], "files": []}
    _, result, main = build(
        make_controller, program(a="1", b="2"), expect(a="1", b="nonsense"), verdict
    )
    assert main == {"a": "1", "b": "2"}
    assert result["execution"]["status"] == "passed"
    assert [t["rejected"] for t in result["tests"]] == [None, "the request says 2"]
    assert [a["status"] for a in result["fix_attempts"]] == ["tests rejected"]


def test_one_answer_can_reject_a_test_and_correct_the_program(make_controller):
    fix = program(a="1", b="2", c="3") | {"verdicts": [
        {"test": 2, "wrong": "program"}, {"test": 3, "working": "no", "wrong": "test"},
    ]}
    _, result, main = build(
        make_controller, program(a="1", b="x", c="3"), expect(a="1", b="2", c="bad"), fix
    )
    assert main["b"] == "2"
    assert result["execution"]["status"] == "passed"
    assert result["fix_attempts"][0]["tests_passed"] == {"before": 1, "after": 2, "of": 2}


@pytest.mark.parametrize("bad_fix", [
    program(a="broken", b="2"),  # repairs one test and breaks another
    program(b="2", c="3"),  # passes more tests, but the example crashes
])
def test_a_change_that_does_not_help_is_undone(make_controller, bad_fix):
    first = program(a="1", b="x", c="x")
    controller, result, main = build(
        make_controller, first, expect(a="1", b="2", c="3"), bad_fix
    )
    assert main == {"a": "1", "b": "x", "c": "x"}
    assert json.loads(result["code"]["files"][0]["code"]) == main
    assert result["fix_attempts"][0]["status"] == "undone"
    assert result["execution"]["status"] == "failed"
    assert "2 of 3 tests fail" in result["execution"]["error"]


def test_a_partial_improvement_is_kept_and_fixing_goes_on(make_controller):
    _, result, main = build(
        make_controller, program(a="1", b="x", c="x"), expect(a="1", b="2", c="3"),
        program(a="1", b="2", c="x"), AgentError("bad json"), program(a="1", b="2", c="3"),
    )
    assert main == {"a": "1", "b": "2", "c": "3"}
    assert [a["status"] for a in result["fix_attempts"]] == ["failed", "fixer error", "passed"]


def test_crashes_and_wrong_answers_share_the_three_attempts(make_controller):
    _, result, _ = build(
        make_controller, program(z="no example"), expect(a="1", b="2", c="3", d="4"),
        program(a="1"), program(a="1", b="2"), program(a="1", b="2", c="3"),
        program(a="1", b="2", c="3", d="4"),
    )
    assert len(result["fix_attempts"]) == 3
    assert result["execution"]["status"] == "failed"


@pytest.mark.parametrize("tester", [AgentError("bad json"), {"tests": []}, {"tests": None}, {}])
def test_without_usable_tests_the_first_check_counts(make_controller, tester):
    _, result, _ = build(make_controller, program(a="1"), tester)
    assert (result["execution"]["status"], result["tests"]) == ("passed", [])


def test_a_program_that_never_ran_and_other_project_types_are_not_tested(make_controller):
    controller = make_controller(
        TableSandbox(), coder=[program(z="1")], fixer=[program(y="1"), program(x="1"), program(w="1")]
    )
    controller.run("x", "CLI Tool", strategy="single")
    assert "tester" not in [agent for agent, _ in controller.llm.asked]
    controller = make_controller(TableSandbox(), coder=[program(a="1")])
    controller.run("x", "Machine Learning Script", strategy="single")
    assert "tester" not in [agent for agent, _ in controller.llm.asked]


def test_docker_trouble_during_the_tests_is_not_called_passed(make_controller):
    class Stops(TableSandbox):
        def run(self, project_dir, entry, cases, mode="script"):
            if len(cases) > 1:
                raise SandboxUnavailable("Docker stopped.")
            return super().run(project_dir, entry, cases, mode)

    controller = make_controller(Stops(), coder=[program(a="1")], tester=[expect(a="1")])
    result = controller.run("x", "CLI Tool", strategy="single")
    assert result["execution"]["status"] == "unchecked"


def test_unusable_tests_are_dropped_and_loose_types_are_accepted():
    good = {"steps": [{"args": [5], "stdout": 7, "files": None, "stdin": None, "exit_code": "1"}]}
    bad = [
        "text", {}, {"steps": []}, {"steps": [{"args": []}]}, {"steps": ["x"]},
        {"steps": [{"stdout": "", "files": {"../evil": "x"}}]},
        {"steps": [{"stdout": "", "files": {"main.py": "print()"}}]},
        {"steps": [{"stdout": "", "files": {"deleted.txt": None}}]},
    ]
    (test,) = clean_tests({"tests": [*bad, good]}, "main.py")
    assert test["steps"] == [{"args": ["5"], "stdout": "7", "files": {}, "stdin": "", "exit_code": 1}]
    assert len(clean_tests({"tests": [good] * 50}, "main.py")) == 8


def test_only_failed_tests_can_be_rejected():
    verdicts = [
        {"test": 1, "wrong": "test"}, {"test": 2, "wrong": "test"}, {"test": 3, "wrong": "program"},
        {"test": "4", "wrong": "test"}, "text", {"wrong": "test"},
    ]
    assert rejected_tests({"verdicts": verdicts}, [1, 2, 3]) == {1: "no reason given"}
    assert rejected_tests({"verdicts": None}, [0]) == {}


@pytest.mark.docker
def test_real_programs_are_tested_with_files_and_several_steps(docker_sandbox, make_controller):
    code = (
        "import sys, pathlib\n"
        "log = pathlib.Path('log'); log.touch()\n"
        "log.write_text(log.read_text() + pathlib.Path(sys.argv[1]).read_text())\n"
        "print(len(log.read_text().split()){extra})"
    )
    answer = {"tests": [{"name": "adds up", "steps": [
        {"files": {"a.txt": "x y\n"}, "args": ["a.txt"], "stdout": "2", "exit_code": 0},
        {"files": {"b.txt": "z\n"}, "args": ["b.txt"], "stdout": "3", "exit_code": 0},
        {"args": ["missing.txt"], "stdout": "", "exit_code": 1},
    ]}]}
    controller = make_controller(
        docker_sandbox, tester=[answer],
        coder=[project(main=code.replace("{extra}", " + 1"), args=["main.py"])],
        fixer=[project(main=code.replace("{extra}", ""), args=["main.py"])],
    )
    result = controller.run("count words", "CLI Tool", strategy="single")
    assert result["fix_attempts"][0]["tests_passed"] == {"before": 0, "after": 1, "of": 1}
    assert result["execution"]["status"] == "passed"
