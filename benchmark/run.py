"""Measures CodeHive on small command-line tasks with hidden tests.

    python -m benchmark.run --verify                check the tasks with the reference solutions
    python -m benchmark.run --split dev             easy tuning tasks (uses your OpenAI credit)
    python -m benchmark.run --split dev-hard        hard tuning tasks
    python -m benchmark.run --split test --runs 3   final measurement

Each strategy writes one program per task and run. It is graded as first written, after the fixer
made it run, and after the tester and the fixer checked its answers, so all three numbers come
from the same program. No agent ever sees the hidden tests.
"""
import argparse
import hashlib
import json
import math
import os
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from agents.llm import LLM, AgentError
from orchestration.controller import STRATEGIES, CodeHiveController, passes, same_text, write_files
from orchestration.sandbox import DockerSandbox

HERE = Path(__file__).resolve().parent
SPLITS = ("dev", "dev-hard", "test")
PROJECT_TYPE = "CLI Tool"
VARIANTS = {  # (strategy, fixer used, tests used)
    ("single", False, False): "One prompt",
    ("single", True, False): "One prompt + fixer",
    ("single", True, True): "One prompt + fixer + tests",
    ("agents", False, False): "Five agents, fixer off",
    ("agents", True, False): "Five agents",
    ("agents", True, True): "Five agents + tests",
}

# US dollars per million input and output tokens, without cache discounts.
# Checked on 2027-01-02: https://developers.openai.com/api/docs/models/gpt-6-luna
PRICES = {"gpt-6-luna": (0.10, 0.50)}


# ---------------- tasks and grading ----------------


def load_tasks(split):
    with open(HERE / f"{split}.toml", "rb") as f:
        tasks = tomllib.load(f)["task"]
    for task in tasks:
        # A case without steps is a single step, written in one line.
        task["cases"] = [
            case if "steps" in case
            else {"files": case.get("files", {}), "steps": [{**case, "files": {}}]}
            for case in task["cases"]
        ]
    return tasks


def step_passes(expected, actual):
    files = actual.get("files", {})
    return (
        actual["exit_code"] == expected.get("exit", 0)
        and same_text(expected.get("stdout", ""), actual["stdout"])
        and all(
            files.get(name) is not None and same_text(text, files[name])
            for name, text in expected.get("files_after", {}).items()
        )
        and all(files.get(name) is None for name in expected.get("missing_after", []))
    )


def step_input(step):
    """What the container gets to see of a step: everything but the expected answers."""
    return {
        "args": step.get("args", []), "stdin": step.get("stdin", ""),
        "files": step.get("files", {}), "remove": step.get("remove", []),
        "read": [*step.get("files_after", {}), *step.get("missing_after", [])],
    }


def grade(sandbox, task, project_dir):
    """Return how many hidden cases pass. The expected answers never enter the container."""
    cases = [
        {"files": case.get("files", {}), "steps": [step_input(step) for step in case["steps"]]}
        for case in task["cases"]
    ]
    results = sandbox.run(project_dir, "main.py", cases)
    return sum(
        all(step_passes(e, a) for e, a in zip(case["steps"], steps, strict=True))
        for case, steps in zip(task["cases"], results, strict=True)
    )


def verify(sandbox, tasks):
    """Every reference solution must pass its own hidden tests."""

    def check(task):
        with tempfile.TemporaryDirectory() as folder:
            solution = (HERE / "solutions" / f"{task['id']}.py").read_text(encoding="utf-8")
            (Path(folder) / "main.py").write_text(solution, encoding="utf-8")
            # Every generated project has these too, and they must not disturb a task.
            for name in ("README.md", "requirements.txt"):
                (Path(folder) / name).write_text("", encoding="utf-8")
            return task["id"], grade(sandbox, task, folder), len(task["cases"])

    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(check, tasks))
    for name, passed, total in results:
        if passed != total:
            print(f"WRONG  {name}: {passed}/{total} cases")
    good = sum(passed == total for _, passed, total in results)
    print(f"{good}/{len(results)} reference solutions pass all their tests")
    return good == len(results)


# ---------------- measuring ----------------


def cost_of(usage, prices):
    if prices is None:
        return None
    return (usage["input_tokens"] * prices[0] + usage["output_tokens"] * prices[1]) / 1_000_000


def add_usage(a, b):
    return {k: a[k] + b[k] if isinstance(a[k], int) else a[k] for k in a}


def compare_with_reference(sandbox, task, tests):
    """Note for each of the tester's tests whether the reference solution passes it.

    Only for the report: this happens after the program is finished, and no agent learns of it.
    """
    with tempfile.TemporaryDirectory() as folder:
        solution = (HERE / "solutions" / f"{task['id']}.py").read_text(encoding="utf-8")
        (Path(folder) / "main.py").write_text(solution, encoding="utf-8")
        cases = [
            {"steps": [{k: s[k] for k in ("files", "args", "stdin")} for s in t["steps"]]}
            for t in tests
        ]
        outputs = sandbox.run(folder, "main.py", cases) if cases else []
    return [{**t, "right": passes(t, o)} for t, o in zip(tests, outputs, strict=True)]


def measure(task, strategy, run, sandbox, folder, prices, make_llm=LLM, saved=None):
    """Write one program and return three records: as written, made to run, and tested.

    With the two saved records of an earlier measurement, only the last stage runs.
    """
    llm = make_llm()
    controller = CodeHiveController(folder, llm=llm, sandbox=sandbox, verbose=False)
    total = len(task["cases"])

    def record(fixer, passed, seconds, result=None, error=None, tests=False, usage=None):
        usage = add_usage(llm.usage(), usage) if usage else llm.usage()
        return {
            "task": task["id"], "run": run, "strategy": strategy, "fixer": fixer, "tests": tests,
            "passed_cases": passed, "cases": total, "solved": passed == total,
            "seconds": round(seconds, 2), "cost_usd": cost_of(usage, prices), "usage": usage,
            "error": error,
            "check": result and result["execution"],
            "fix_attempts": [dict(a) for a in result["fix_attempts"]] if result else [],
            "code": result and result["code"],
        }

    def test_stage(first, second, result):
        start = time.monotonic()
        controller.test_and_fix(result)
        seconds = second["seconds"] + time.monotonic() - start
        if result["execution"]["status"] == "unchecked":
            raise RuntimeError(result["execution"]["error"])
        passed = second["passed_cases"]
        if result["code"] != second["code"]:
            passed = grade(sandbox, task, result["project_dir"])
        usage = second["usage"] if saved else None
        third = record(True, passed, seconds, result, tests=True, usage=usage)
        third["written_tests"] = compare_with_reference(sandbox, task, result["tests"])
        return [first, second, third]

    if saved:
        first, second = saved
        if second["error"]:
            return [first, second, {**second, "tests": True}]
        project_dir = Path(folder) / "project"
        write_files(project_dir, second["code"])
        return test_stage(first, second, {
            "request": task["prompt"].strip(), "project_type": PROJECT_TYPE,
            "project_dir": str(project_dir), "code": second["code"], "tests": [],
            "execution": second["check"], "fix_attempts": list(second["fix_attempts"]),
        })

    start = time.monotonic()
    try:
        result = controller.generate(task["prompt"].strip(), PROJECT_TYPE, strategy)
    except (AgentError, ValueError) as exc:  # the model's answer was unusable: a real failure
        seconds = time.monotonic() - start
        stages = [(False, False), (True, False), (True, True)]
        return [record(f, 0, seconds, error=str(exc), tests=t) for f, t in stages]
    seconds = time.monotonic() - start
    first = record(False, grade(sandbox, task, result["project_dir"]), seconds, result)

    start = time.monotonic()
    controller.check_and_fix(result)
    seconds += time.monotonic() - start
    if result["execution"]["status"] == "unchecked":
        raise RuntimeError(result["execution"]["error"])
    passed = first["passed_cases"]
    if result["code"] != first["code"]:
        passed = grade(sandbox, task, result["project_dir"])
    return test_stage(first, record(True, passed, seconds, result), result)


def interval(records):
    """95% Wilson interval for the solve rate.

    The sample size is the number of tasks, not runs: repeating a task is not new evidence
    about other tasks.
    """
    n, z = len({r["task"] for r in records}), 1.96
    rate = sum(r["solved"] for r in records) / len(records)
    middle = rate + z * z / (2 * n)
    spread = z * math.sqrt(rate * (1 - rate) / n + z * z / (4 * n * n))
    low, high = ((middle + side * spread) / (1 + z * z / n) for side in (-1, 1))
    return max(0.0, low), min(1.0, high)


def report(data):
    """Turn the saved results into a Markdown table."""
    meta, records = data["meta"], data["records"]
    lines = [
        f"Split: {meta['split']} · {meta['tasks']} tasks × {meta['runs']} run(s) · "
        f"model: {meta['model']} (reasoning: {meta['reasoning'] or 'default'}) · {meta['started'][:10]}",
        "",
        "| Version | Tasks solved | 95% interval | Wrong, but passed its own check "
        "| Cost per task | Time per task |",
        "|---|--:|--:|--:|--:|--:|",
    ]
    for variant, name in VARIANTS.items():
        rows = [r for r in records if (r["strategy"], r["fixer"], r.get("tests", False)) == variant]
        if not rows:
            continue
        low, high = interval(rows)
        unnoticed = sum(
            not r["solved"] for r in rows if (r.get("check") or {}).get("status") == "passed"
        )
        costs = [r["cost_usd"] for r in rows]
        cost = "unknown" if None in costs else f"${sum(costs) / len(rows):.5f}"
        lines.append(
            f"| {name} | {sum(r['solved'] for r in rows)}/{len(rows)} "
            f"({sum(r['solved'] for r in rows) / len(rows):.0%}) | {low:.0%} to {high:.0%} "
            f"| {unnoticed if variant[1] else '–'} | {cost} | {sum(r['seconds'] for r in rows) / len(rows):.1f} s |"
        )
    never = sorted(
        {r["task"] for r in records} - {r["task"] for r in records if r["solved"]}
    )
    lines += ["", f"Never solved by any version: {', '.join(never) or 'none'}."]
    written = [t for r in records for t in r.get("written_tests", [])]
    if written:
        right = sum(t["right"] for t in written)
        rejected = [t for t in written if t["rejected"]]
        lines += ["", f"The tester wrote {len(written)} tests, and {right} ({right / len(written):.0%}) "
                      f"agree with the reference solutions. The fixer rejected {len(rejected)}, and "
                      f"{sum(not t['right'] for t in rejected)} of those were really wrong."]
    if meta["problems"]:
        lines += ["", f"**Incomplete:** {len(meta['problems'])} measurement(s) did not run. "
                      "Don't report these numbers."]
    return "\n".join(lines) + "\n"


def git(*args):
    done = subprocess.run(
        ["git", *args], cwd=HERE, stdin=subprocess.DEVNULL, capture_output=True, text=True
    )
    return done.stdout.strip()


def load_programs(paths):
    """Read saved results as {(task, strategy, run): (first, second record)}. Later files win."""
    programs = {}
    for path in paths:
        records = json.loads(path.read_text(encoding="utf-8"))["records"]
        for r in records:
            if not r.get("tests"):
                key = r["task"], r["strategy"], r["run"]
                programs.setdefault(key, {})[r["fixer"]] = {**r, "tests": False}
    return {key: (pair[False], pair[True]) for key, pair in programs.items()}


def benchmark(tasks, options, sandbox, make_llm=LLM, programs=None):
    probe = make_llm()
    prices = tuple(options.price) if options.price else PRICES.get(probe.model)
    if prices is None:
        sys.exit(f"No price known for {probe.model}. Add --price INPUT OUTPUT (dollars per million).")
    records, problems, lock, spent = [], [], threading.Lock(), 0.0
    stop = threading.Event()
    started = datetime.now().isoformat(timespec="seconds")

    def job(item):
        nonlocal spent
        run, task, strategy = item
        saved = programs and programs[task["id"], strategy, run]
        label = f"{task['id']} ({strategy}, run {run})"
        if stop.is_set():
            with lock:
                problems.append(f"{label}: skipped")
            return
        try:
            with tempfile.TemporaryDirectory() as folder:
                new = measure(task, strategy, run, sandbox, folder, prices, make_llm, saved)
        except Exception as exc:  # network, credit or Docker trouble says nothing about CodeHive
            stop.set()
            with lock:
                problems.append(f"{label}: {type(exc).__name__}: {exc}")
            return
        with lock:
            records.extend(new)
            spent += new[-1]["cost_usd"] - (saved[-1]["cost_usd"] if saved else 0)
            marks = " -> ".join(f"{r['passed_cases']}/{r['cases']}" for r in new)
            print(f"{label}: {marks}   total ${spent:.4f}", flush=True)
            if spent >= options.max_cost and not stop.is_set():
                stop.set()
                print(f"Reached the spending limit of ${options.max_cost}.")

    items = [
        (run, task, strategy)
        for run in range(1, options.runs + 1) for task in tasks for strategy in STRATEGIES
        if programs is None or (task["id"], strategy, run) in programs
    ]
    with ThreadPoolExecutor(options.workers) as pool:
        list(pool.map(job, items))

    source = (HERE / f"{options.split}.toml").read_bytes().replace(b"\r\n", b"\n")
    meta = {
        "started": started, "split": options.split, "tasks": len(tasks), "runs": options.runs,
        "model": probe.model, "reasoning": probe.reasoning, "prices": prices,
        "commit": git("rev-parse", "HEAD"), "uncommitted_changes": bool(git("status", "--porcelain")),
        "tasks_sha256": hashlib.sha256(source).hexdigest(), "problems": problems,
        "reused_programs": programs is not None,
    }
    records.sort(key=lambda r: (r["run"], r["task"], r["strategy"], r["fixer"], r["tests"]))
    return {"meta": meta, "records": records}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--verify", action="store_true", help="check the tasks, without any model")
    parser.add_argument("--split", choices=SPLITS, default="dev")
    parser.add_argument("--runs", type=int, default=1, help="repeats per task and strategy")
    parser.add_argument("--limit", type=int, help="only the first N tasks, for a quick try")
    parser.add_argument("--tasks", nargs="+", metavar="ID", help="only these tasks")
    parser.add_argument("--reuse", nargs="+", type=Path, metavar="FILE",
                        help="test the programs in these saved results instead of writing new ones")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--max-cost", type=float, default=1.0, help="stop after about this many dollars")
    parser.add_argument("--price", type=float, nargs=2, metavar=("INPUT", "OUTPUT"))
    parser.add_argument("--report", type=Path, help="print the table of a saved results file")
    options = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")  # also when the output goes to a file on Windows

    if options.report:
        print(report(json.loads(options.report.read_text(encoding="utf-8"))))
        return
    sandbox = DockerSandbox()
    sandbox.check()
    if options.verify:
        sys.exit(0 if verify(sandbox, [t for split in SPLITS for t in load_tasks(split)]) else 1)
    if not os.getenv("OPENAI_API_KEY"):
        sys.exit("OPENAI_API_KEY is not set. Copy .env.example to .env and add it.")

    tasks = load_tasks(options.split)
    if options.tasks:
        unknown = set(options.tasks) - {t["id"] for t in tasks}
        if unknown:
            sys.exit(f"Not in {options.split}: {', '.join(sorted(unknown))}")
        tasks = [t for t in tasks if t["id"] in options.tasks]
    programs = load_programs(options.reuse) if options.reuse else None
    data = benchmark(tasks[: options.limit], options, sandbox, programs=programs)
    folder = HERE / "results"
    folder.mkdir(exist_ok=True)
    name = f"{data['meta']['started'].replace(':', '').replace('T', '-')}-{options.split}"
    name += "-trial" if options.limit or options.tasks else ""
    (folder / f"{name}.json").write_text(json.dumps(data, indent=1), encoding="utf-8")
    for problem in data["meta"]["problems"][:5]:
        print("PROBLEM", problem, file=sys.stderr)
    if data["records"]:
        (folder / f"{name}.md").write_text(report(data), encoding="utf-8")
        print("\n" + report(data))
    print(f"Saved to benchmark/results/{name}.json")


if __name__ == "__main__":
    main()
