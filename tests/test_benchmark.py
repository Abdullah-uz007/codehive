import json
from argparse import Namespace
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from openai import APIStatusError, APITimeoutError

from benchmark import run as bench
from tests.conftest import FakeLLM, project


def test_the_readme_shows_the_saved_results():
    root = Path(bench.HERE).parent
    saved = root / "benchmark" / "results" / "2027-01-02-145340-test.json"
    readme = (root / "README.md").read_text(encoding="utf-8").replace("**", "")
    data = json.loads(saved.read_text(encoding="utf-8"))
    rows = [line for line in bench.report(data).splitlines() if line.startswith("| ")]
    assert len(rows) == 2 + 6 + 3
    assert [row for row in rows if row not in readme] == []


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


OPTIONS = Namespace(price=None, max_cost=1.0, runs=1, workers=1, split="dev", give_up=[])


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


REQUEST = httpx.Request("POST", "https://example.com")


def endless_llm():
    """A model that keeps writing until the time limit, in every try."""
    timeout = APITimeoutError(request=REQUEST)
    return PricedLLM(coder=[timeout], planner=[timeout])


@pytest.mark.parametrize("error, answers", [
    (None, True),
    (APIStatusError("no access", response=httpx.Response(403, request=REQUEST), body=None), True),
    (APIStatusError("broken", response=httpx.Response(503, request=REQUEST), body=None), False),
    (APITimeoutError(request=REQUEST), False),
])
def test_an_outage_is_recognised(monkeypatch, error, answers):
    def retrieve(model):
        if error:
            raise error

    client = SimpleNamespace(models=SimpleNamespace(retrieve=retrieve))
    monkeypatch.setattr(bench, "OpenAI", lambda **_: client)
    assert bench.api_answers("m") is answers


def test_an_answer_that_never_ends_counts_as_not_solved(monkeypatch):
    monkeypatch.setattr(bench, "api_answers", lambda model: True)
    data = bench.benchmark(bench.load_tasks("dev")[:2], OPTIONS, SimpleNamespace(), endless_llm)
    assert data["meta"]["finished"]
    assert len(data["records"]) == 2 * 2 * 3
    assert not any(r["solved"] for r in data["records"])
    text = bench.report(data)
    assert "| One prompt + fixer + tests | 0/2 (0%) | 0% to 66% | 0 | unknown | unknown |" in text
    assert "in 4 case(s) the model never finished its answer" in text


def test_a_time_out_during_an_outage_is_not_counted_as_a_failure(monkeypatch):
    monkeypatch.setattr(bench, "api_answers", lambda model: False)
    data = bench.benchmark(bench.load_tasks("dev")[:2], OPTIONS, SimpleNamespace(), endless_llm)
    assert data["records"] == []
    assert "timed out" in data["meta"]["problems"][0]


def stages(task, strategy, run=1, solved=(True, True, True)):
    """The three records of one program: as written, made to run, and tested."""
    return [
        record(task, strategy, fixer, good, run) | {"tests": tests}
        for (fixer, tests), good in zip([(False, False), (True, False), (True, True)], solved)
    ]


def test_versions_are_compared_task_by_task():
    records = [
        *stages("a", "single", solved=(False, False, True)),  # the test step repairs it
        *stages("b", "single", solved=(True, True, False)),  # the test step breaks it
        *stages("c", "single", solved=(False, False, True)),
        *stages("d", "single", solved=(False, False, False)),
    ]
    new, old = ("single", True, True), ("single", True, False)
    assert bench.difference(records, new, old)[0] == 0.25
    assert bench.effect_of_tests(records, "single") == (2, 3, 1, 1)
    # Runs of one task belong together, so repeating everything doesn't make the interval smaller.
    assert bench.difference(records * 3, new, old) == bench.difference(records, new, old)


def test_the_interval_of_a_difference_is_close_to_the_textbook_formula():
    records = []
    for n in range(30):
        records += stages(f"t{n:02}", "single", solved=(False, False, n < 10))
    gap, low, high = bench.difference(records, ("single", True, True), ("single", True, False))
    spread = 1.96 * (1 / 3 * 2 / 3 / 30) ** 0.5
    assert gap == pytest.approx(1 / 3)
    assert low == pytest.approx(gap - spread, abs=0.02)
    assert high == pytest.approx(gap + spread, abs=0.02)


def test_an_interrupted_run_is_finished_without_measuring_anything_twice(monkeypatch):
    measured, saved, online = [], [], []

    def measure(task, strategy, run, *_):
        if len(measured) == 5 and not online:
            raise ConnectionError("no internet")
        measured.append((task["id"], strategy, run))
        return stages(task["id"], strategy, run)

    monkeypatch.setattr(bench, "measure", measure)
    monkeypatch.setattr(bench, "system_changed", lambda commit: commit == "other code")
    tasks = bench.load_tasks("dev")
    first = bench.benchmark(tasks, OPTIONS, None, PricedLLM, save=lambda d: saved.append(json.dumps(d)))
    assert len(first["records"]) == 15
    assert "Incomplete" in bench.report(first)
    # Every finished program was saved at once, in case the computer is switched off.
    assert [len(json.loads(text)["records"]) for text in saved] == [3, 6, 9, 12, 15]
    assert "Incomplete" in bench.report(json.loads(saved[-1]))

    online.append(True)
    earlier = json.loads(json.dumps(first))
    whole = bench.benchmark(tasks, OPTIONS, None, PricedLLM, earlier=earlier)
    assert len(measured) == len(set(measured)) == 20
    assert len(whole["records"]) == 60
    text = bench.report(whole)
    assert "Incomplete" not in text
    assert "interrupted 1 time(s)" in text
    assert whole["meta"]["interruptions"][0]["programs_done"] == 5

    for key, value, name in [
        ("tasks_sha256", "other tasks", "tasks_sha256"), ("commit", "other code", "CodeHive itself"),
        ("runs", 9, "runs"),
    ]:
        changed = {"meta": first["meta"] | {key: value}, "records": []}
        with pytest.raises(SystemExit, match=name):
            bench.benchmark(tasks, OPTIONS, None, PricedLLM, earlier=changed)


def test_a_commit_that_git_does_not_know_counts_as_another_system():
    assert bench.system_changed("0" * 40)


def test_what_is_given_up_counts_as_not_solved_without_another_try(monkeypatch):
    measured, online = [], []

    def measure(task, strategy, run, *_):
        if not online:
            raise ConnectionError("no internet")
        measured.append((task["id"], strategy))
        return stages(task["id"], strategy, run)

    monkeypatch.setattr(bench, "measure", measure)
    monkeypatch.setattr(bench, "system_changed", lambda commit: False)
    tasks = bench.load_tasks("dev")
    first = bench.benchmark(tasks, OPTIONS, None, PricedLLM)
    online.append(True)
    options = Namespace(**{**vars(OPTIONS), "give_up": [f"{tasks[0]['id']}:single"]})
    whole = bench.benchmark(tasks, options, None, PricedLLM, earlier=first)
    assert whole["meta"]["finished"]
    assert len(measured) == 19 and (tasks[0]["id"], "single") not in measured
    text = bench.report(whole)
    assert "| One prompt + fixer + tests | 9/10 (90%) |" in text
    assert "| $0.00100 | 3.0 s |" in text  # averages of the nine programs that came
    assert f"{tasks[0]['id']} (One prompt): 1" in text


def test_results_are_saved_even_while_another_program_reads_them(tmp_path, monkeypatch):
    file = tmp_path / "results.json"
    file.write_text("old", encoding="utf-8")
    replace, refusals = Path.replace, [PermissionError("in use"), OSError(22, "Invalid argument")]

    def refuse_twice(self, target):
        if refusals:
            raise refusals.pop()
        return replace(self, target)

    monkeypatch.setattr(Path, "replace", refuse_twice)
    monkeypatch.setattr(bench.time, "sleep", lambda seconds: None)
    assert bench.write_whole(file, "new") == file
    assert file.read_text(encoding="utf-8") == "new"
    assert list(tmp_path.iterdir()) == [file]


def test_money_that_an_interrupted_run_spent_counts_for_the_limit(monkeypatch):
    def measure(task, strategy, run, *_):
        return stages(task["id"], strategy, run)  # every program costs $0.001

    monkeypatch.setattr(bench, "measure", measure)
    monkeypatch.setattr(bench, "system_changed", lambda commit: False)
    tasks, options = bench.load_tasks("dev"), Namespace(**{**vars(OPTIONS), "max_cost": 0.0055})
    first = bench.benchmark(tasks, options, None, PricedLLM)
    assert len(first["records"]) == 6 * 3
    second = bench.benchmark(tasks, options, None, PricedLLM, earlier=first)
    assert len(second["records"]) == 7 * 3
