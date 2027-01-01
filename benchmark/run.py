"""Measures CodeHive on small command-line tasks with hidden tests.

    python -m benchmark.run --verify                check the tasks with the reference solutions
    python -m benchmark.run --split dev             tuning tasks (uses your OpenAI credit)
    python -m benchmark.run --split test --runs 3   final measurement

Each strategy writes one program per task and run. It is graded as first written, and again after
the fix loop, so both numbers come from the same program. The fixer never sees the hidden tests.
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
from orchestration.controller import STRATEGIES, CodeHiveController
from orchestration.sandbox import DockerSandbox

HERE = Path(__file__).resolve().parent
PROJECT_TYPE = "CLI Tool"
VARIANTS = {
    ("single", False): "One prompt",
    ("single", True): "One prompt + fixer",
    ("agents", False): "Five agents, fixer off",
    ("agents", True): "Five agents",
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
            else {"files": case.get("files", {}), "steps": [{**case, "files": None}]}
            for case in task["cases"]
        ]
    return tasks


def same_text(a, b):
    def clean(text):
        return "\n".join(line.rstrip() for line in text.splitlines()).rstrip("\n")

    return clean(a) == clean(b)


def step_passes(expected, actual):
    return actual["exit_code"] == expected.get("exit", 0) and same_text(
        expected.get("stdout", ""), actual["stdout"]
    )


def grade(sandbox, task, project_dir):
    """Return how many hidden cases pass. The expected answers never enter the container."""
    cases = [
        {
            "files": case.get("files", {}),
            "steps": [{"args": s.get("args", []), "stdin": s.get("stdin", "")} for s in case["steps"]],
        }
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


def measure(task, strategy, run, sandbox, folder, prices, make_llm=LLM):
    """Write one program and return two records: before and after the fix loop."""
    llm = make_llm()
    controller = CodeHiveController(folder, llm=llm, sandbox=sandbox, verbose=False)
    total = len(task["cases"])

    def record(fixer, passed, seconds, result=None, error=None):
        usage = llm.usage()
        return {
            "task": task["id"], "run": run, "strategy": strategy, "fixer": fixer,
            "passed_cases": passed, "cases": total, "solved": passed == total,
            "seconds": round(seconds, 2), "cost_usd": cost_of(usage, prices), "usage": usage,
            "error": error,
            "check": result and result["execution"],
            "fix_attempts": [dict(a) for a in result["fix_attempts"]] if result else [],
            "code": result and result["code"],
        }

    start = time.monotonic()
    try:
        result = controller.generate(task["prompt"].strip(), PROJECT_TYPE, strategy)
    except (AgentError, ValueError) as exc:  # the model's answer was unusable: a real failure
        seconds = time.monotonic() - start
        return [record(f, 0, seconds, error=str(exc)) for f in (False, True)]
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
    return [first, record(True, passed, seconds, result)]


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
        "| Version | Tasks solved | 95% interval | Hidden cases passed | Cost per task | Time per task |",
        "|---|--:|--:|--:|--:|--:|",
    ]
    for (strategy, fixer), name in VARIANTS.items():
        rows = [r for r in records if r["strategy"] == strategy and r["fixer"] == fixer]
        if not rows:
            continue
        low, high = interval(rows)
        cases = sum(r["passed_cases"] for r in rows) / sum(r["cases"] for r in rows)
        costs = [r["cost_usd"] for r in rows]
        cost = "unknown" if None in costs else f"${sum(costs) / len(rows):.5f}"
        lines.append(
            f"| {name} | {sum(r['solved'] for r in rows)}/{len(rows)} "
            f"({sum(r['solved'] for r in rows) / len(rows):.0%}) | {low:.0%} to {high:.0%} "
            f"| {cases:.0%} | {cost} | {sum(r['seconds'] for r in rows) / len(rows):.1f} s |"
        )
    never = sorted(
        {r["task"] for r in records} - {r["task"] for r in records if r["solved"]}
    )
    lines += ["", f"Never solved by any version: {', '.join(never) or 'none'}."]
    if meta["problems"]:
        lines += ["", f"**Incomplete:** {len(meta['problems'])} measurement(s) did not run. "
                      "Don't report these numbers."]
    return "\n".join(lines) + "\n"


def git(*args):
    done = subprocess.run(
        ["git", *args], cwd=HERE, stdin=subprocess.DEVNULL, capture_output=True, text=True
    )
    return done.stdout.strip()


def benchmark(tasks, options, sandbox, make_llm=LLM):
    probe = make_llm()
    prices = tuple(options.price) if options.price else PRICES.get(probe.model)
    if prices is None:
        sys.exit(f"No price known for {probe.model}. Add --price INPUT OUTPUT (dollars per million).")
    records, problems, lock = [], [], threading.Lock()
    stop = threading.Event()
    started = datetime.now().isoformat(timespec="seconds")

    def job(item):
        run, task, strategy = item
        label = f"{task['id']} ({strategy}, run {run})"
        if stop.is_set():
            with lock:
                problems.append(f"{label}: skipped")
            return
        try:
            with tempfile.TemporaryDirectory() as folder:
                new = measure(task, strategy, run, sandbox, folder, prices, make_llm)
        except Exception as exc:  # network, credit or Docker trouble says nothing about CodeHive
            stop.set()
            with lock:
                problems.append(f"{label}: {type(exc).__name__}: {exc}")
            return
        with lock:
            records.extend(new)
            spent = sum(r["cost_usd"] for r in records if r["fixer"])
            marks = " -> ".join(f"{r['passed_cases']}/{r['cases']}" for r in new)
            print(f"{label}: {marks}   total ${spent:.4f}", flush=True)
            if spent >= options.max_cost and not stop.is_set():
                stop.set()
                print(f"Reached the spending limit of ${options.max_cost}.")

    items = [
        (run, task, strategy)
        for run in range(1, options.runs + 1) for task in tasks for strategy in STRATEGIES
    ]
    with ThreadPoolExecutor(options.workers) as pool:
        list(pool.map(job, items))

    source = (HERE / f"{options.split}.toml").read_bytes().replace(b"\r\n", b"\n")
    meta = {
        "started": started, "split": options.split, "tasks": len(tasks), "runs": options.runs,
        "model": probe.model, "reasoning": probe.reasoning, "prices": prices,
        "commit": git("rev-parse", "HEAD"), "uncommitted_changes": bool(git("status", "--porcelain")),
        "tasks_sha256": hashlib.sha256(source).hexdigest(), "problems": problems,
    }
    records.sort(key=lambda r: (r["run"], r["task"], r["strategy"], r["fixer"]))
    return {"meta": meta, "records": records}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--verify", action="store_true", help="check the tasks, without any model")
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    parser.add_argument("--runs", type=int, default=1, help="repeats per task and strategy")
    parser.add_argument("--limit", type=int, help="only the first N tasks, for a quick try")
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
        sys.exit(0 if verify(sandbox, load_tasks("dev") + load_tasks("test")) else 1)
    if not os.getenv("OPENAI_API_KEY"):
        sys.exit("OPENAI_API_KEY is not set. Copy .env.example to .env and add it.")

    data = benchmark(load_tasks(options.split)[: options.limit], options, sandbox)
    folder = HERE / "results"
    folder.mkdir(exist_ok=True)
    name = f"{data['meta']['started'].replace(':', '').replace('T', '-')}-{options.split}"
    name += "-trial" if options.limit else ""
    (folder / f"{name}.json").write_text(json.dumps(data, indent=1), encoding="utf-8")
    for problem in data["meta"]["problems"][:5]:
        print("PROBLEM", problem, file=sys.stderr)
    if data["records"]:
        (folder / f"{name}.md").write_text(report(data), encoding="utf-8")
        print("\n" + report(data))
    print(f"Saved to benchmark/results/{name}.json")


if __name__ == "__main__":
    main()
