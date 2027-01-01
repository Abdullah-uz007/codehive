import json
from argparse import Namespace
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest

from benchmark import run as bench
from tests.conftest import FakeLLM, project


def test_the_splits_have_the_promised_sizes_and_share_no_task():
    dev, test = (
        [t["id"] for t in bench.load_tasks(split)] for split in ("dev", "test")
    )
    assert (len(dev), len(test)) == (10, 30)
    assert len(set(dev + test)) == 40
    solutions = {p.stem for p in (bench.HERE / "solutions").glob("*.py")}
    assert solutions == set(dev + test)


@pytest.mark.parametrize("expected, actual, passes", [
    ({"stdout": "a\nb"}, {"stdout": "a  \nb\n\n", "exit_code": 0}, True),
    ({"stdout": "a\nb"}, {"stdout": "a b", "exit_code": 0}, False),
    ({"stdout": "a"}, {"stdout": " a", "exit_code": 0}, False),
    ({"stdout": "a"}, {"stdout": "a", "exit_code": 1}, False),
    ({"exit": 1}, {"stdout": "", "exit_code": 1}, True),
    ({"exit": 1}, {"stdout": "Invalid", "exit_code": 1}, False),
    ({"exit": 1}, {"stdout": "", "exit_code": None}, False),
])
def test_step_grading(expected, actual, passes):
    assert bench.step_passes(expected, actual) is passes


def record(task, strategy, fixer, solved, run=1, cost=0.001):
    return {
        "task": task, "run": run, "strategy": strategy, "fixer": fixer, "solved": solved,
        "passed_cases": 2 if solved else 1, "cases": 2, "seconds": 3.0, "cost_usd": cost,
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
    assert "| One prompt | 1/2 (50%) | 9% to 91% | 75% | $0.00100 | 3.0 s |" in text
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
def test_both_measurements_come_from_the_same_program(docker_sandbox):
    """The first version crashes, the fixer repairs it, and only the second one is solved."""
    task = next(t for t in bench.load_tasks("dev") if t["id"] == "caesar")
    good = (bench.HERE / "solutions" / "caesar.py").read_text(encoding="utf-8")
    example = {"args": ["encode", "1"], "stdin": "a"}

    def make_llm():
        return PricedLLM(
            planner=[{}], researcher=[{}], architect=[{}],
            coder=[project(main="raise SystemExit(5)", **example)],
            fixer=[project(main=good, **example)],
        )

    data = bench.benchmark([task], OPTIONS, docker_sandbox, make_llm)
    assert data["meta"]["problems"] == []
    got = [(r["strategy"], r["fixer"], r["solved"], r["usage"]["calls"]) for r in data["records"]]
    assert got == [
        ("agents", False, False, 4), ("agents", True, True, 5),
        ("single", False, False, 1), ("single", True, True, 2),
    ]
    assert data["records"][2]["cost_usd"] == pytest.approx(0.0006)
    json.dumps(data)


def test_the_interval_stays_honest_with_few_tasks_and_ignores_repeats():
    two = [record("a", "single", False, True), record("b", "single", False, True)]
    low, high = bench.interval(two)
    assert (round(low, 2), high) == (0.34, 1.0)
    assert bench.interval(two * 3) == (low, high)


@pytest.mark.docker
def test_programs_that_do_nothing_solve_no_task(docker_sandbox, tmp_path):
    tasks = bench.load_tasks("dev") + bench.load_tasks("test")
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
