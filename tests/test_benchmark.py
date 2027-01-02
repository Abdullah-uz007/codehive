import json
from argparse import Namespace
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest

from benchmark import run as bench
from tests.conftest import FakeLLM, project


def test_the_splits_have_the_promised_sizes_and_share_no_task():
    splits = {name: [t["id"] for t in bench.load_tasks(name)] for name in bench.SPLITS}
    assert {name: len(ids) for name, ids in splits.items()} == {
        "dev": 10, "dev-hard": 10, "test": 30,
    }
    every = [task for ids in splits.values() for task in ids]
    assert len(set(every)) == 50
    assert {p.stem for p in (bench.HERE / "solutions").glob("*.py")} == set(every)


@pytest.mark.parametrize("expected, actual, passes", [
    ({"stdout": "a\nb"}, {"stdout": "a  \nb\n\n", "exit_code": 0}, True),
    ({"stdout": "a\nb"}, {"stdout": "a b", "exit_code": 0}, False),
    ({"stdout": "a"}, {"stdout": " a", "exit_code": 0}, False),
    ({"stdout": "a"}, {"stdout": "a", "exit_code": 1}, False),
    ({"exit": 1}, {"stdout": "", "exit_code": 1}, True),
    ({"exit": 1}, {"stdout": "Invalid", "exit_code": 1}, False),
    ({"exit": 1}, {"stdout": "", "exit_code": None}, False),
    ({"files_after": {"a": "1"}}, {"stdout": "", "exit_code": 0, "files": {"a": "1\n"}}, True),
    ({"files_after": {"a": "1"}}, {"stdout": "", "exit_code": 0, "files": {"a": "2"}}, False),
    ({"files_after": {"a": "1"}}, {"stdout": "", "exit_code": 0, "files": {"a": None}}, False),
    ({"missing_after": ["a"]}, {"stdout": "", "exit_code": 0, "files": {"a": ""}}, False),
    ({"missing_after": ["a"]}, {"stdout": "", "exit_code": 0, "files": {"a": None}}, True),
])
def test_step_grading(expected, actual, passes):
    assert bench.step_passes(expected, actual) is passes


def record(task, strategy, fixer, solved, run=1, cost=0.001):
    return {
        "task": task, "run": run, "strategy": strategy, "fixer": fixer, "solved": solved,
        "passed_cases": 2 if solved else 1, "cases": 2, "seconds": 3.0, "cost_usd": cost,
        "check": {"status": "passed"} if fixer else None,
    }


def test_the_report_counts_correctly():
    meta = {
        "split": "dev", "tasks": 2, "runs": 1, "model": "m", "reasoning": "low",
        "started": "2027-01-02T10:00:00", "problems": [],
    }
    records = [
        record("a", "single", False, True), record("b", "single", False, False),
        record("a", "agents", True, True), record("b", "agents", True, False),
    ]
    text = bench.report({"meta": meta, "records": records})
    assert "| One prompt | 1/2 (50%) | 9% to 91% | – | $0.00100 | 3.0 s |" in text
    assert "| Five agents | 1/2 (50%) | 9% to 91% | 1 | $0.00100 | 3.0 s |" in text
    assert "Never solved by any version: b." in text
    assert "Incomplete" not in text
    meta["problems"] = ["x"]
    assert "Incomplete" in bench.report({"meta": meta, "records": records})


class PricedLLM(FakeLLM):
    model, reasoning = "gpt-6-luna", "low"

    def usage(self):
        calls = len(self.asked)
        return {"model": self.model, "calls": calls, "input_tokens": calls * 1000,
                "output_tokens": calls * 1000}


OPTIONS = Namespace(price=None, max_cost=1.0, runs=1, workers=1, split="dev")


@pytest.mark.docker
def test_all_measurements_come_from_the_same_program(docker_sandbox, tmp_path):
    """The program crashes, then it runs but is wrong, and the tests lead to the right one."""
    task = next(t for t in bench.load_tasks("dev") if t["id"] == "caesar")
    good = (bench.HERE / "solutions" / "caesar.py").read_text(encoding="utf-8")
    example = {"args": ["encode", "1"], "stdin": "a"}
    right = {"steps": [example | {"stdout": "b"}]}
    wrong = {"steps": [example | {"stdout": "z"}]}
    last_steps = {
        "tester": [{"tests": [right, wrong]}],
        "fixer": [project(main=good, **example) | {"verdicts": [{"test": 2, "wrong": "test"}]}],
    }

    def make_llm():
        return PricedLLM(
            planner=[{}], researcher=[{}], architect=[{}],
            coder=[project(main="raise SystemExit(5)", **example)],
            tester=last_steps["tester"],
            fixer=[project(main="print('a')", **example), *last_steps["fixer"]],
        )

    data = bench.benchmark([task], OPTIONS, docker_sandbox, make_llm)
    assert data["meta"]["problems"] == []
    got = [(r["strategy"], r["fixer"], r["solved"], r["usage"]["calls"]) for r in data["records"]]
    assert got == [
        ("agents", False, False, 4), ("agents", True, False, 5), ("agents", True, True, 7),
        ("single", False, False, 1), ("single", True, False, 2), ("single", True, True, 4),
    ]
    assert data["records"][3]["cost_usd"] == pytest.approx(0.0006)
    assert [t["right"] for t in data["records"][5]["written_tests"]] == [True, False]
    text = bench.report(data)
    assert "wrote 4 tests, and 2 (50%) agree" in text
    assert "rejected 2, and 2 of those were really wrong" in text

    # The same programs again from the saved file: only the last stage is new.
    saved = tmp_path / "saved.json"
    saved.write_text(json.dumps(data), encoding="utf-8")
    again = bench.benchmark(
        [task], OPTIONS, docker_sandbox, lambda: PricedLLM(**last_steps), bench.load_programs([saved])
    )
    assert again["meta"]["problems"] == []
    for old, new in zip(data["records"], again["records"], strict=True):
        assert {k: v for k, v in old.items() if k != "seconds"} == {
            k: v for k, v in new.items() if k != "seconds"
        }


def test_the_interval_stays_honest_with_few_tasks_and_ignores_repeats():
    two = [record("a", "single", False, True), record("b", "single", False, True)]
    low, high = bench.interval(two)
    assert (round(low, 2), high) == (0.34, 1.0)
    assert bench.interval(two * 3) == (low, high)


@pytest.mark.docker
def test_programs_that_do_nothing_solve_no_task(docker_sandbox, tmp_path):
    tasks = [t for split in bench.SPLITS for t in bench.load_tasks(split)]
    (tmp_path / "main.py").write_text("")
    with ThreadPoolExecutor(4) as pool:
        passed = list(pool.map(lambda t: bench.grade(docker_sandbox, t, tmp_path), tasks))
    assert [t["id"] for t, n in zip(tasks, passed) if n == len(t["cases"])] == []
    assert sum(passed) > 0  # blank answers are right in a few cases, so the programs did run


def test_an_outage_stops_the_run_and_is_not_counted_as_a_failure():
    def make_llm():
        return PricedLLM(
            coder=[ConnectionError("no internet")], planner=[ConnectionError("no internet")]
        )

    data = bench.benchmark(bench.load_tasks("dev"), OPTIONS, SimpleNamespace(), make_llm)
    assert data["records"] == []
    assert len(data["meta"]["problems"]) == 20
    assert "no internet" in data["meta"]["problems"][0]
