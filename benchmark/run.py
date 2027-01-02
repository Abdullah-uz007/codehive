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
import random
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from openai import APIStatusError, APITimeoutError, OpenAI, OpenAIError

from agents.llm import LLM, AgentError
from orchestration.controller import STRATEGIES, CodeHiveController, passes, same_text, write_files
from orchestration.sandbox import DockerSandbox

HERE = Path(__file__).resolve().parent
SPLITS = ("dev", "dev-hard", "test")
PROJECT_TYPE = "CLI Tool"
STAGES = [(False, False), (True, False), (True, True)]  # (fixer used, tests used)
NO_PROGRAM = "The model never finished its answer."
VARIANTS = {  # (strategy, fixer used, tests used)
    ("single", False, False): "One prompt",
    ("single", True, False): "One prompt + fixer",
    ("single", True, True): "One prompt + fixer + tests",
    ("agents", False, False): "Five agents, fixer off",
    ("agents", True, False): "Five agents",
    ("agents", True, True): "Five agents + tests",
}
COMPARISONS = [  # (what is new, version with it, version without it)
    ("Test step, after one prompt + fixer", ("single", True, True), ("single", True, False)),
    ("Test step, after five agents", ("agents", True, True), ("agents", True, False)),
    ("Five agents instead of one prompt, both with fixer and tests",
     ("agents", True, True), ("single", True, True)),
]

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


def api_answers(model):
    """A free request that shows whether OpenAI can be reached at all."""
    try:
        OpenAI(timeout=20).models.retrieve(model)
    except APIStatusError as exc:
        return exc.status_code < 500  # a refusal is an answer too
    except OpenAIError:
        return False
    return True


def no_program(task, strategy, run):
    """The records of a program that never came. The user gets nothing, so it counts as not solved.

    OpenAI doesn't say what an unfinished answer cost, so averages of cost and time leave it out.
    """
    return [
        {
            "task": task["id"], "run": run, "strategy": strategy, "fixer": fixer, "tests": tests,
            "passed_cases": 0, "cases": len(task["cases"]), "solved": False, "seconds": None,
            "cost_usd": None, "usage": None, "error": NO_PROGRAM, "check": None,
            "fix_attempts": [], "code": None,
        }
        for fixer, tests in STAGES
    ]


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
        return [record(f, 0, seconds, error=str(exc), tests=t) for f, t in STAGES]
    except APITimeoutError:  # the answer took longer than the time limit in every try
        if not api_answers(llm.model):
            raise  # an outage says nothing about CodeHive
        return no_program(task, strategy, run)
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


def version(r):
    return r["strategy"], r["fixer"], r.get("tests", False)


def difference(records, new, old, samples=10_000):
    """Return the difference in solve rate between two versions, with its 95% interval.

    Both versions had the same tasks, so they are compared task by task. The interval comes from
    drawing the tasks again and again with replacement (bootstrap). All runs of a task stay
    together, because they are not independent.
    """

    def rates(wanted):
        solved = {}
        for r in records:
            if version(r) == wanted:
                solved.setdefault(r["task"], []).append(r["solved"])
        return {task: sum(runs) / len(runs) for task, runs in solved.items()}

    a, b = rates(new), rates(old)
    gaps = [a[task] - b[task] for task in sorted(a.keys() & b.keys())]
    if not gaps:
        return None
    draw = random.Random(0)
    means = sorted(sum(draw.choices(gaps, k=len(gaps))) / len(gaps) for _ in range(samples))
    return sum(gaps) / len(gaps), means[samples // 40], means[-samples // 40 - 1]


def effect_of_tests(records, strategy):
    """Return how many wrong programs the test step repaired and how many correct ones it broke.

    The result is (repaired, wrong before, broken, correct before).
    """
    before, after = (
        {
            (r["task"], r["run"]): r["solved"] for r in records
            if version(r) == (strategy, True, tests) and r.get("error") != NO_PROGRAM
        }
        for tests in (False, True)
    )
    pairs = [(before[key], after[key]) for key in before.keys() & after.keys()]
    wrong, right = ([new for old, new in pairs if old is state] for state in (False, True))
    return sum(wrong), len(wrong), len(right) - sum(right), len(right)


def report(data):
    """Turn the saved results into Markdown tables."""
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
        rows = [r for r in records if version(r) == variant]
        if not rows:
            continue
        low, high = interval(rows)
        unnoticed = sum(
            not r["solved"] for r in rows if (r.get("check") or {}).get("status") == "passed"
        )
        came = [r for r in rows if r.get("error") != NO_PROGRAM]
        cost = f"${sum(r['cost_usd'] for r in came) / len(came):.5f}" if came else "unknown"
        seconds = f"{sum(r['seconds'] for r in came) / len(came):.1f} s" if came else "unknown"
        lines.append(
            f"| {name} | {sum(r['solved'] for r in rows)}/{len(rows)} "
            f"({sum(r['solved'] for r in rows) / len(rows):.0%}) | {low:.0%} to {high:.0%} "
            f"| {unnoticed if variant[1] else '–'} | {cost} | {seconds} |"
        )
    never = sorted(
        {r["task"] for r in records} - {r["task"] for r in records if r["solved"]}
    )
    lines += ["", f"Never solved by any version: {', '.join(never) or 'none'}."]
    gaps = [(name, difference(records, new, old)) for name, new, old in COMPARISONS]
    if any(gap for _, gap in gaps):
        lines += ["", "| What is new | Difference in solve rate | 95% interval |", "|---|--:|--:|"]
        for name, gap in gaps:
            if gap:
                middle, low, high = (f"{round(100 * value):+d}" for value in gap)
                lines.append(f"| {name} | {middle} points | {low} to {high} |")
        lines.append("")
    for strategy, name in (("single", "One prompt + fixer"), ("agents", "Five agents")):
        repaired, wrong, broken, right = effect_of_tests(records, strategy)
        if wrong or right:
            lines.append(f"- {name}: the test step repaired {repaired} of {wrong} wrong programs and "
                         f"broke {broken} of {right} correct ones.")
    written = [t for r in records for t in r.get("written_tests", [])]
    if written:
        right = sum(t["right"] for t in written)
        rejected = [t for t in written if t["rejected"]]
        lines += ["", f"The tester wrote {len(written)} tests, and {right} ({right / len(written):.0%}) "
                      f"agree with the reference solutions. The fixer rejected {len(rejected)}, and "
                      f"{sum(not t['right'] for t in rejected)} of those were really wrong."]
    missing = Counter(
        f"{r['task']} ({VARIANTS[r['strategy'], False, False]})" for r in records
        if r.get("error") == NO_PROGRAM and r["tests"]
    )
    if missing:
        names = ", ".join(f"{name}: {count}" for name, count in sorted(missing.items()))
        lines += ["", f"**No program:** in {sum(missing.values())} case(s) the model never finished its answer "
                      f"({names}). They count as not solved, and the averages of cost and time leave them out."]
    if meta.get("interruptions"):
        lines += ["", f"The run was interrupted {len(meta['interruptions'])} time(s) and then finished. "
                      "Nothing was measured twice."]
    if meta["problems"] or not meta.get("finished", True):
        lines += ["", f"**Incomplete:** {len(meta['problems']) or 'an unknown number of'} measurement(s) "
                      "did not run. Don't report these numbers."]
    return "\n".join(lines) + "\n"


def write_whole(file, text):
    """Replace a file in one step, so a crash leaves the old version or the new one, never half of it.

    Windows refuses while another program, such as Git, reads the file. So this tries again for a while.
    """
    new = file.with_suffix(".tmp")
    new.write_text(text, encoding="utf-8")
    for _ in range(40):
        try:
            return new.replace(file)
        except OSError:
            time.sleep(0.25)
    return new.replace(file)


def git(*args):
    done = subprocess.run(
        ["git", *args], cwd=HERE, stdin=subprocess.DEVNULL, capture_output=True, text=True
    )
    return done.stdout.strip()


def system_changed(commit):
    """Is CodeHive itself, the thing being measured, different from this commit?"""
    done = subprocess.run(
        ["git", "diff", "--quiet", commit, "--", "agents", "orchestration", "sandbox", "requirements.txt"],
        cwd=HERE.parent, stdin=subprocess.DEVNULL, capture_output=True,
    )
    return done.returncode != 0  # also when Git doesn't know the commit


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


def benchmark(tasks, options, sandbox, make_llm=LLM, programs=None, earlier=None, save=None):
    """Measure every task, strategy and run. "earlier" is the data of an interrupted run to finish."""
    probe = make_llm()
    prices = tuple(options.price) if options.price else PRICES.get(probe.model)
    if prices is None:
        sys.exit(f"No price known for {probe.model}. Add --price INPUT OUTPUT (dollars per million).")
    source = (HERE / f"{options.split}.toml").read_bytes().replace(b"\r\n", b"\n")
    changes = git("status", "--porcelain", "--", ":/", ":(exclude,top)benchmark/results")
    meta = {
        "started": datetime.now().isoformat(timespec="seconds"), "split": options.split,
        "tasks": len(tasks), "runs": options.runs,
        "model": probe.model, "reasoning": probe.reasoning, "prices": prices,
        "commit": git("rev-parse", "HEAD"), "uncommitted_changes": bool(changes),
        "tasks_sha256": hashlib.sha256(source).hexdigest(), "reused_programs": programs is not None,
        "interruptions": [], "problems": [], "finished": False,
    }
    records, problems, lock = [], meta["problems"], threading.Lock()
    if earlier:
        old = earlier["meta"]
        changed = [
            key for key in ("split", "tasks", "runs", "model", "reasoning", "tasks_sha256")
            if old[key] != meta[key]
        ]
        if system_changed(old["commit"]):
            changed.append("CodeHive itself")
        if changed:
            sys.exit(f"This run can't be finished, because these have changed: {', '.join(changed)}")
        records = list(earlier["records"])
        interruption = {
            "programs_done": sum(r["tests"] for r in records),
            "reason": (old["problems"] or ["stopped from outside"])[0],
            "continued_with_commit": meta["commit"],
        }
        meta.update(
            started=old["started"], commit=old["commit"],
            uncommitted_changes=old["uncommitted_changes"] or meta["uncommitted_changes"],
            interruptions=[*old.get("interruptions", []), interruption],
        )
    data = {"meta": meta, "records": records}
    done = {(r["run"], r["task"], r["strategy"]) for r in records}
    spent = sum(r["cost_usd"] or 0 for r in records if r["tests"])  # the last stage has the whole cost
    stop = threading.Event()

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
            if f"{task['id']}:{strategy}" in options.give_up:
                new = no_program(task, strategy, run)
            else:
                with tempfile.TemporaryDirectory() as folder:
                    new = measure(task, strategy, run, sandbox, folder, prices, make_llm, saved)
        except Exception as exc:  # network, credit or Docker trouble says nothing about CodeHive
            stop.set()
            with lock:
                problems.append(f"{label}: {type(exc).__name__}: {exc}")
            return
        with lock:
            records.extend(new)
            spent += (new[-1]["cost_usd"] or 0) - ((saved[-1]["cost_usd"] or 0) if saved else 0)
            marks = " -> ".join(f"{r['passed_cases']}/{r['cases']}" for r in new)
            print(f"{label}: {marks}   total ${spent:.4f}", flush=True)
            if save:
                save(data)
            if spent >= options.max_cost and not stop.is_set():
                stop.set()
                print(f"Reached the spending limit of ${options.max_cost}.")

    items = [
        (run, task, strategy)
        for run in range(1, options.runs + 1) for task in tasks for strategy in STRATEGIES
        if (programs is None or (task["id"], strategy, run) in programs)
        and (run, task["id"], strategy) not in done
    ]
    with ThreadPoolExecutor(options.workers) as pool:
        list(pool.map(job, items))

    meta["finished"] = not problems
    records.sort(key=lambda r: (r["run"], r["task"], r["strategy"], r["fixer"], r["tests"]))
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--verify", action="store_true", help="check the tasks, without any model")
    parser.add_argument("--split", choices=SPLITS, default="dev")
    parser.add_argument("--runs", type=int, default=1, help="repeats per task and strategy")
    parser.add_argument("--limit", type=int, help="only the first N tasks, for a quick try")
    parser.add_argument("--tasks", nargs="+", metavar="ID", help="only these tasks")
    parser.add_argument("--reuse", nargs="+", type=Path, metavar="FILE",
                        help="test the programs in these saved results instead of writing new ones")
    parser.add_argument("--resume", type=Path, metavar="FILE",
                        help="finish an interrupted run: only what is missing in this file runs")
    parser.add_argument("--give-up", nargs="+", default=[], metavar="ID:STRATEGY",
                        help="with --resume: the model never finishes these, so count them as not solved")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--max-cost", type=float, default=1.0, help="stop after about this many dollars")
    parser.add_argument("--price", type=float, nargs=2, metavar=("INPUT", "OUTPUT"))
    parser.add_argument("--report", type=Path, help="print the table of a saved results file")
    options = parser.parse_args()
    if options.resume and options.reuse:
        parser.error("--resume and --reuse don't work together")
    if options.give_up and not options.resume:
        parser.error("--give-up only works with --resume")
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
    unknown = set(options.give_up) - {f"{t['id']}:{s}" for t in tasks for s in STRATEGIES}
    if unknown:
        sys.exit(f"Can't give up what isn't measured: {', '.join(sorted(unknown))}")
    programs = load_programs(options.reuse) if options.reuse else None
    earlier = json.loads(options.resume.read_text(encoding="utf-8")) if options.resume else None

    def save(data):
        """Happens after every program, so a crash can't lose results that were paid for."""
        name = f"{data['meta']['started'].replace(':', '').replace('T', '-')}-{options.split}"
        name += "-trial" if options.limit or options.tasks else ""
        file = HERE / "results" / f"{name}.json"
        file.parent.mkdir(exist_ok=True)
        return write_whole(file, json.dumps(data, indent=1))

    data = benchmark(tasks[: options.limit], options, sandbox, programs=programs, earlier=earlier, save=save)
    file = save(data)
    for problem in data["meta"]["problems"][:5]:
        print("PROBLEM", problem, file=sys.stderr)
    if data["records"]:
        file.with_suffix(".md").write_text(report(data), encoding="utf-8")
        print("\n" + report(data))
    print(f"Saved to benchmark/results/{file.name}")


if __name__ == "__main__":
    main()
