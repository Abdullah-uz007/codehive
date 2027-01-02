"""Runs generated projects in a locked-down Docker container, never on this computer."""
import json
import re
import subprocess
import uuid
from pathlib import Path

IMAGE = "codehive-sandbox"
SANDBOX_DIR = Path(__file__).resolve().parent.parent / "sandbox"
BUILD_COMMAND = "docker build -t codehive-sandbox sandbox"

LIMITS = [
    "--network", "none",
    "--memory", "512m", "--memory-swap", "512m",
    "--cpus", "1",
    "--pids-limit", "128",
    "--read-only",
    "--tmpfs", "/work:rw,size=64m,uid=1000,gid=1000,mode=0755",
    "--tmpfs", "/tmp:rw,size=64m,uid=1000,gid=1000,mode=0755",
    "--cap-drop", "ALL",
    "--security-opt", "no-new-privileges",
]


class SandboxUnavailable(RuntimeError):
    """Docker isn't running, or the sandbox image hasn't been built."""


def allowed_packages():
    """Names of the third-party packages installed in the sandbox image."""
    lines = (SANDBOX_DIR / "requirements.txt").read_text(encoding="utf-8").splitlines()
    return [re.split(r"[=<>~]", x)[0].strip() for x in lines if x.strip() and not x.startswith("#")]


class DockerSandbox:
    def __init__(self, image=IMAGE, timeout=10):
        self.image = image
        self.timeout = timeout

    def check(self):
        """Raise SandboxUnavailable with a useful message when projects can't be run."""
        try:
            engine = subprocess.run(
                ["docker", "version", "--format", "{{.Server.Version}}"],
                stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30,
            )
        except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
            raise SandboxUnavailable("Docker isn't installed or doesn't respond.") from exc
        if engine.returncode != 0:
            raise SandboxUnavailable("Docker isn't running. Start Docker Desktop and try again.")
        image = subprocess.run(
            ["docker", "image", "inspect", self.image],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=30,
        )
        if image.returncode != 0:
            raise SandboxUnavailable(f"The sandbox image is missing. Build it with: {BUILD_COMMAND}")

    def run(self, project_dir, entry, cases, mode="script"):
        """Run every case and return, per case, a list with one result per step."""
        root = Path(project_dir)
        project = {
            path.relative_to(root).as_posix(): path.read_bytes().decode("utf-8")
            for path in sorted(root.rglob("*")) if path.is_file()
        }
        job = {
            "mode": mode, "entry": entry, "timeout": self.timeout,
            "project": project, "cases": cases,
        }
        name = f"codehive-{uuid.uuid4().hex[:12]}"
        command = ["docker", "run", "--rm", "-i", "--name", name, *LIMITS, self.image]
        steps = sum(len(case["steps"]) for case in cases)
        try:
            done = subprocess.run(
                command, input=json.dumps(job).encode(), capture_output=True,
                # The harness enforces the real limit. This only catches a stuck container.
                timeout=60 + steps * (self.timeout + 15),
            )
        except subprocess.TimeoutExpired:
            subprocess.run(
                ["docker", "kill", name], stdin=subprocess.DEVNULL, capture_output=True
            )
            return self._all_failed(cases, "The sandbox stopped responding.")
        if done.returncode == 125:  # Docker itself failed, so this says nothing about the project
            raise SandboxUnavailable(done.stderr.decode("utf-8", "replace").strip())
        try:
            return json.loads(done.stdout)
        except ValueError:
            reason = done.stderr.decode("utf-8", "replace").strip()[-2000:]
            return self._all_failed(cases, f"The sandbox crashed or ran out of memory. {reason}")

    @staticmethod
    def _all_failed(cases, reason):
        failed = {"exit_code": None, "timed_out": False, "stdout": "", "stderr": reason}
        return [[dict(failed) for _ in case["steps"]] for case in cases]
