"""Plans, writes, checks and repairs a generated project."""
import re
import shutil
import time
from pathlib import Path, PurePosixPath

from agents.architect_agent import run_architect
from agents.code_agent import run_code_agent
from agents.fix_agent import run_fix_agent
from agents.llm import LLM, AgentError
from agents.planner_agent import run_planner
from agents.research_agent import run_research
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
STRATEGIES = ("agents", "single")
MAX_FIXES = 3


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

    def run(self, request, project_type=DEFAULT_TYPE, strategy="agents"):
        """Generate, check and repair a project, then copy it to generated_code/."""
        result = self.generate(request, project_type, strategy)
        self.check_and_fix(result)
        self._sync_latest_project(result["project_dir"])
        result["usage"] = self.llm.usage()
        return result

    def generate(self, request, project_type=DEFAULT_TYPE, strategy="agents"):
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
