"""Plans, writes, checks and repairs a generated project."""
import json
import re
import shutil
import tempfile
import time
from pathlib import Path, PurePosixPath

from agents.architect_agent import run_architect
from agents.code_agent import run_code_agent
from agents.fix_agent import run_fix_agent
from agents.llm import LLM, AgentError
from agents.planner_agent import run_planner
from agents.research_agent import run_research
from agents.tester_agent import run_tester
from orchestration.sandbox import DockerSandbox, SandboxUnavailable, allowed_packages

DEFAULT_TYPE = "General Python Project"

# project type -> (entry file, how the sandbox checks it)
PROJECTS = {
    "Flask API": ("app.py", "flask"),
    "Streamlit App": ("app.py", "streamlit"),
    "CLI Tool": ("main.py", "script"),
    "Machine Learning Script": ("main.py", "script"),
    DEFAULT_TYPE: ("main.py", "script"),
}
PROJECT_TYPES = list(PROJECTS)
# Only these print answers that can be known before the program exists.
TESTED_TYPES = ("CLI Tool", DEFAULT_TYPE)
STRATEGIES = ("agents", "single")
DEFAULT_STRATEGY = "single"  # five agents cost more and were not clearly better in the benchmark
MAX_FIXES = 3
MAX_TESTS = 8


class CodeHiveController:
    def __init__(self, project_root=None, llm=None, sandbox=None, verbose=True):
        self.project_root = Path(project_root or Path.cwd()).resolve()
        self.projects_root = self.project_root / "generated_projects"
        self.latest_dir = self.project_root / "generated_code"
        self.llm = llm or LLM()
        self.sandbox = sandbox or DockerSandbox()
        self.packages = allowed_packages()
        self.verbose = verbose

    def log(self, msg):
        if self.verbose:
            print(f"[CodeHive] {msg}")

    # ---------------- MAIN RUN ----------------

    def run(self, request, project_type=DEFAULT_TYPE, strategy=DEFAULT_STRATEGY):
        """Generate, check, test and repair a project, then copy it to generated_code/."""
        result = self.generate(request, project_type, strategy)
        self.check_and_fix(result)
        self.test_and_fix(result)
        self._sync_latest_project(result["project_dir"])
        result["usage"] = self.llm.usage()
        return result

    def generate(self, request, project_type=DEFAULT_TYPE, strategy=DEFAULT_STRATEGY):
        """Write a first version. "single" skips the planning agents and asks the coder directly."""
        if project_type not in PROJECTS:
            project_type = DEFAULT_TYPE
        if strategy not in STRATEGIES:
            raise ValueError(f"Unknown strategy: {strategy}")
        entry, _ = PROJECTS[project_type]
        plan = research = architecture = design = None

        if strategy == "agents":
            self.log("Planner agent running")
            plan = run_planner(self.llm, request, project_type)
            self.log("Research agent running")
            research = run_research(self.llm, request, plan, project_type, self.packages)
            self.log("Architect agent running")
            architecture = run_architect(self.llm, request, plan, research, project_type, entry)
            design = {"plan": plan, "research": research, "architecture": architecture}

        self.log("Code agent running")
        code = run_code_agent(self.llm, request, design, project_type, entry, self.packages)
        code = merge_code({"files": []}, code)
        if not code["files"]:
            raise AgentError("The coder returned no files.")

        project_dir = self._create_project_dir(project_type)
        write_files(project_dir, code)
        return {
            "request": request,
            "project_type": project_type,
            "strategy": strategy,
            "project_dir": str(project_dir),
            "plan": plan,
            "research": research,
            "architecture": architecture,
            "code": code,
            "execution": None,
            "fix_attempts": [],
            "tests": [],
        }

    # ---------------- CHECK AND FIX ----------------

    def check(self, result):
        """Run the project once in the sandbox. Status: passed, failed or unchecked."""
        entry, mode = PROJECTS[result["project_type"]]
        names = {f["name"] for f in result["code"]["files"]}
        if entry not in names:
            return {"status": "failed", "error": f"The entry file {entry} is missing."}
        try:
            self.sandbox.check()
            step = self.sandbox.run(
                result["project_dir"], entry, [{"steps": [result["code"]["example_run"]]}], mode
            )[0][0]
        except SandboxUnavailable as exc:
            return {"status": "unchecked", "error": f"The project was not run. {exc}"}

        error = explain_failure(step, mode, self.sandbox.timeout, self.packages)
        outcome = {"status": "failed" if error else "passed", "stdout": step["stdout"]}
        if error:
            outcome["error"] = error
        return outcome

    def check_and_fix(self, result):
        """Check the project and let the fixer repair it, up to MAX_FIXES times."""
        self.log("Checking the project in the sandbox")
        result["execution"] = self.check(result)

        while result["execution"]["status"] == "failed" and len(result["fix_attempts"]) < MAX_FIXES:
            error = result["execution"]["error"]
            attempt = {"number": len(result["fix_attempts"]) + 1, "input_error": error}
            result["fix_attempts"].append(attempt)
            self.log(f"Check failed, fix {attempt['number']}/{MAX_FIXES}: {error[-200:]}")
            entry, _ = PROJECTS[result["project_type"]]
            try:
                changes = run_fix_agent(
                    self.llm, result["request"], result["code"], error,
                    result["project_type"], entry, self.packages,
                )
                fixed = merge_code(result["code"], changes)
            except (AgentError, ValueError) as exc:
                attempt.update(status="fixer error", error=str(exc))
                continue
            if fixed == result["code"]:
                attempt.update(status="no change", error="The fixer changed nothing.")
                break
            result["code"] = fixed
            write_files(result["project_dir"], fixed)
            result["execution"] = self.check(result)
            attempt["status"] = result["execution"]["status"]
        return result

    # ---------------- TEST AND FIX ----------------

    def test_and_fix(self, result):
        """Test a program that runs, and let the fixer correct wrong answers.

        The tests come from the request alone: the tester never sees the program. They can be
        wrong, so the fixer may reject a test, and a change only stays when it makes more of the
        other tests pass.
        """
        if result["project_type"] not in TESTED_TYPES or result["execution"]["status"] != "passed":
            return result
        entry, _ = PROJECTS[result["project_type"]]
        self.log("Tester agent running")
        try:
            answer = run_tester(self.llm, result["request"], MAX_TESTS)
            result["tests"] = clean_tests(answer, entry)
        except AgentError as exc:
            self.log(f"Continuing without tests: {exc}")
        if result["tests"]:
            try:
                self._fix_wrong_answers(result, entry)
            except SandboxUnavailable as exc:
                error = f"The tests were not run. {exc}"
                result["execution"] = {"status": "unchecked", "error": error}
        return result

    def _fix_wrong_answers(self, result, entry):
        tests = result["tests"]
        example, outputs = self._run_tests(result["code"], tests, entry)
        while True:
            for test, steps in zip(tests, outputs, strict=True):
                test["passed"] = passes(test, steps)
            failing = still_failing(tests)
            if not failing or len(result["fix_attempts"]) >= MAX_FIXES:
                break

            error = "\n\n".join(explain_wrong_answer(n + 1, tests[n], outputs[n]) for n in failing)
            attempt = {"number": len(result["fix_attempts"]) + 1, "input_error": error}
            result["fix_attempts"].append(attempt)
            self.log(f"{len(failing)} of {len(tests)} tests fail, fix {attempt['number']}/{MAX_FIXES}")
            try:
                changes = run_fix_agent(
                    self.llm, result["request"], result["code"], error,
                    result["project_type"], entry, self.packages, wrong_answers=True,
                )
                fixed = merge_code(result["code"], changes)
            except (AgentError, ValueError) as exc:
                attempt.update(status="fixer error", error=str(exc))
                continue

            rejected = rejected_tests(changes, failing)
            for n, reason in rejected.items():
                tests[n]["rejected"] = reason
            attempt["rejected_tests"] = [n + 1 for n in rejected]
            if fixed == result["code"]:
                attempt["status"] = "tests rejected" if rejected else "no change"
                if rejected:
                    continue
                break

            new_example, new_outputs = self._run_tests(fixed, tests, entry)
            open_tests = [n for n, t in enumerate(tests) if not t["rejected"]]
            before = sum(tests[n]["passed"] for n in open_tests)
            after = sum(passes(tests[n], new_outputs[n]) for n in open_tests)
            attempt["tests_passed"] = {"before": before, "after": after, "of": len(open_tests)}
            if new_example["exit_code"] != 0 or after <= before:
                attempt.update(status="undone", error="The change didn't make more tests pass.")
                break
            result["code"], example, outputs = fixed, new_example, new_outputs
            write_files(result["project_dir"], fixed)
            attempt["status"] = "passed" if after == len(open_tests) else "failed"

        result["execution"] = {"status": "passed", "stdout": example["stdout"]}
        failing = still_failing(tests)
        if failing:
            details = "\n\n".join(
                explain_wrong_answer(n + 1, tests[n], outputs[n]) for n in failing
            )
            result["execution"].update(
                status="failed", error=f"{len(failing)} of {len(tests)} tests fail.\n\n{details}"
            )

    def _run_tests(self, code, tests, entry):
        """Run the example and every test. Returns the example's result and each test's steps."""
        cases = [[code["example_run"]], *(test["steps"] for test in tests)]
        # The container doesn't get to see the expected answers.
        cases = [
            {"steps": [{k: s[k] for k in ("files", "args", "stdin") if k in s} for s in steps]}
            for steps in cases
        ]
        with tempfile.TemporaryDirectory() as folder:  # the project only changes if a fix is kept
            write_files(folder, code)
            (example,), *outputs = self.sandbox.run(folder, entry, cases)
        return example, outputs

    # ---------------- PROJECT FOLDERS ----------------

    def _create_project_dir(self, project_type):
        slug = re.sub(r"[^a-z0-9]+", "_", project_type.lower()).strip("_")
        base = f"{time.strftime('%Y%m%d_%H%M%S')}_{slug}"
        self.projects_root.mkdir(parents=True, exist_ok=True)
        counter = 1
        while True:
            folder = self.projects_root / (base if counter == 1 else f"{base}_{counter}")
            try:
                folder.mkdir()
                return folder
            except FileExistsError:
                counter += 1

    def _sync_latest_project(self, project_dir):
        if self.latest_dir.exists():
            shutil.rmtree(self.latest_dir)
        shutil.copytree(project_dir, self.latest_dir)


# ---------------- HELPERS ----------------


def explain_failure(step, mode, timeout, packages):
    """Say what went wrong in words the fixer can use, or return None if nothing did."""
    output = f"\nOutput:\n{step['stdout'][-3000:]}\nErrors:\n{step['stderr'][-6000:]}"
    if step["timed_out"]:
        waiting = "did not answer on port 5000" if mode == "flask" else "did not finish"
        return f"The program {waiting} within {timeout} seconds.{output}"
    if mode == "flask":
        status = step.get("http_status")
        if status is None:
            return f"The server stopped before answering a request (exit code {step['exit_code']}).{output}"
        return f"The server answered with HTTP status {status}.{output}" if status >= 500 else None
    if step["exit_code"] == 0:
        return None
    if "ModuleNotFoundError" in step["stderr"]:
        output += f"\nOnly these third-party packages are available: {', '.join(packages)}"
    if step["exit_code"] in (-9, 137):
        output += "\nThe program was killed, probably for using more than 512 MB of memory."
    return f"The program ended with exit code {step['exit_code']}.{output}"


def same_text(a, b):
    """Compare two outputs, ignoring spaces at line ends and blank lines at the end."""

    def clean(text):
        return "\n".join(line.rstrip() for line in text.splitlines()).rstrip("\n")

    return clean(a) == clean(b)


def passes(test, outputs):
    return all(
        got["exit_code"] == step["exit_code"] and same_text(step["stdout"], got["stdout"])
        for step, got in zip(test["steps"], outputs, strict=True)
    )


def still_failing(tests):
    return [n for n, test in enumerate(tests) if not test["passed"] and not test["rejected"]]


def explain_wrong_answer(number, test, outputs):
    """Show a failed test up to its first wrong step, with the expected and the real output."""
    lines = [f"Test {number}: {test['name']}"]
    for n, (step, got) in enumerate(zip(test["steps"], outputs, strict=True), 1):
        wrong = not passes({"steps": [step]}, [got])
        lines.append(f"Step {n}: arguments {json.dumps(step['args'])}")
        lines += [f"File {name}:\n{text}" for name, text in step["files"].items()]
        if step["stdin"]:
            lines.append(f"Standard input:\n{step['stdin']}")
        lines.append(f"The test expects exit code {step['exit_code']} and this output:\n{step['stdout']}")
        if wrong:
            code = "no exit code, it was stopped" if got["timed_out"] else f"exit code {got['exit_code']}"
            lines.append(f"The program gave {code} and this output:\n{got['stdout'][-3000:]}")
            if got["stderr"]:
                lines.append(f"Standard error:\n{got['stderr'][-2000:]}")
            break
        lines.append("The program gave the same.")
    return "\n".join(lines)


def clean_tests(answer, entry):
    """Keep the usable tests of the tester's answer, in the format the sandbox needs."""
    tests = answer.get("tests")
    if not isinstance(tests, list):
        raise AgentError("The tester's answer has no list of tests.")
    good = []
    for test in tests:
        try:
            steps = [
                {
                    "files": {clean_name(k): v for k, v in (step.get("files") or {}).items()},
                    "args": [str(a) for a in step.get("args") or []],
                    "stdin": str(step.get("stdin") or ""),
                    "stdout": str(step["stdout"]),
                    "exit_code": int(step.get("exit_code", 0)),
                }
                for step in test["steps"]
            ]
            if not all(isinstance(v, str) for s in test["steps"] for v in (s.get("files") or {}).values()):
                continue
            name = str(test.get("name") or "unnamed")
        except (AttributeError, KeyError, TypeError, ValueError):
            continue
        if steps and not any(entry in step["files"] for step in steps):
            good.append({"name": name, "steps": steps, "passed": None, "rejected": None})
    return good[:MAX_TESTS]


def rejected_tests(changes, failing):
    """Return {test index: reason} for the failed tests that the fixer calls wrong."""
    rejected = {}
    verdicts = changes.get("verdicts")
    for verdict in verdicts if isinstance(verdicts, list) else []:
        if isinstance(verdict, dict) and verdict.get("wrong") == "test":
            number = verdict.get("test")
            if isinstance(number, int) and number - 1 in failing:
                rejected[number - 1] = str(verdict.get("working") or "no reason given")
    return rejected


def clean_name(name):
    """Return a safe relative path with forward slashes, or raise ValueError."""
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Every generated file needs a name.")
    text = name.strip().replace("\\", "/")
    path = PurePosixPath(text)
    if path.is_absolute() or ".." in path.parts or ":" in text or not path.parts:
        raise ValueError(f"Unsafe file name: {name}")
    return path.as_posix()


def merge_code(code, changes):
    """Apply an agent's answer on top of the current project, keeping untouched files."""
    new_files = changes.get("files", [])
    if not isinstance(new_files, list):
        raise AgentError("The agent's answer has no list of files.")
    files = {f["name"]: f["code"] for f in code["files"]}
    for item in new_files:
        if not isinstance(item, dict) or not isinstance(item.get("code"), str):
            raise AgentError("The agent returned a file without code.")
        files[clean_name(item.get("name"))] = item["code"]

    run = changes.get("example_run", code.get("example_run"))
    run = run if isinstance(run, dict) else {}
    args = run.get("args") if isinstance(run.get("args"), list) else []
    return {
        "files": [{"name": name, "code": text} for name, text in files.items()],
        "example_run": {"args": [str(a) for a in args], "stdin": str(run.get("stdin") or "")},
    }


def write_files(project_dir, code):
    root = Path(project_dir).resolve()
    for file in code["files"]:
        path = (root / clean_name(file["name"])).resolve()
        if not path.is_relative_to(root):
            raise ValueError(f"Unsafe file name: {file['name']}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(file["code"], encoding="utf-8", newline="")
