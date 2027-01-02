"""Runs a generated project inside the sandbox container.

Reads one JSON job from stdin and prints one JSON list of results to stdout.
The project's files arrive inside the job, so no folder of the host is mounted. Every
case gets a fresh copy, so cases can't affect each other, while the steps inside one
case share files.

Job: {"mode": "script" | "flask" | "streamlit", "entry": "main.py", "timeout": 10,
      "project": {"main.py": "print(1)"},
      "cases": [{"files": {"in.txt": "..."}, "steps": [{"args": [], "stdin": ""}]}]}

A step can also delete files ("remove", with patterns such as *.txt) and write files ("files")
before it runs, and ask for the content of files afterwards ("read").
"""
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

WORK = Path("/work")
OUT = Path("/tmp/codehive-out")
MAX_OUTPUT = 20_000
FLASK_URL = "http://127.0.0.1:5000/"

STREAMLIT_CHECK = """
import sys
from streamlit.testing.v1 import AppTest
app = AppTest.from_file(sys.argv[1], default_timeout=float(sys.argv[2])).run()
for error in app.exception:
    print(error.message, *(error.stack_trace or []), sep="\\n", file=sys.stderr)
sys.exit(1 if app.exception else 0)
"""


def write_files(folder, files):
    for name, text in files.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="")


def read_text(path):
    return path.read_bytes().decode("utf-8", "replace") if path.is_file() else None


def read_output(path):
    """Return the output, keeping both ends when it is very long."""
    with open(path, "rb") as f:
        size = f.seek(0, os.SEEK_END)
        f.seek(0)
        if size <= MAX_OUTPUT:
            data = f.read()
        else:
            half = MAX_OUTPUT // 2
            head = f.read(half)
            f.seek(-half, os.SEEK_END)
            data = head + b"\n... output cut ...\n" + f.read()
    return data.decode("utf-8", "replace")


def kill_group(process):
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    process.wait()


def start(command, cwd, stdin=""):
    OUT.mkdir(exist_ok=True)
    (OUT / "in").write_text(stdin, encoding="utf-8")
    with open(OUT / "in", "rb") as i, open(OUT / "out", "wb") as o, open(OUT / "err", "wb") as e:
        return subprocess.Popen(
            command, cwd=cwd, stdin=i, stdout=o, stderr=e, start_new_session=True
        )


def result(exit_code, timed_out=False, **extra):
    return {
        "exit_code": exit_code,
        "timed_out": timed_out,
        "stdout": read_output(OUT / "out"),
        "stderr": read_output(OUT / "err"),
        **extra,
    }


def run_to_end(command, cwd, timeout, stdin=""):
    process = start(command, cwd, stdin)
    timed_out = False
    try:
        process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
    exit_code = None if timed_out else process.returncode
    kill_group(process)  # also ends anything the program left in the background
    return result(exit_code, timed_out)


def run_flask(entry, cwd, timeout):
    """A web server passes when it answers a request without a server error."""
    process = start([sys.executable, entry], cwd)
    deadline = time.monotonic() + timeout
    status = None
    while time.monotonic() < deadline and process.poll() is None:
        try:
            with urllib.request.urlopen(FLASK_URL, timeout=2) as response:
                status = response.status
            break
        except urllib.error.HTTPError as error:  # 404 on "/" still means it is serving
            status = error.code
            break
        except OSError:
            time.sleep(0.2)
    exit_code = process.poll()
    kill_group(process)
    return result(exit_code, status is None and exit_code is None, http_status=status)


def main():
    job = json.load(sys.stdin)
    entry, timeout = job["entry"], job["timeout"]
    results = []
    for number, case in enumerate(job["cases"]):
        cwd = WORK / str(number)
        cwd.mkdir()
        write_files(cwd, job["project"])
        write_files(cwd, case.get("files", {}))
        steps = []
        for step in case["steps"]:
            for pattern in step.get("remove", []):
                for path in list(cwd.glob(pattern)):
                    path.unlink()
            write_files(cwd, step.get("files", {}))
            if job["mode"] == "flask":
                steps.append(run_flask(entry, cwd, timeout))
            elif job["mode"] == "streamlit":
                command = [sys.executable, "-c", STREAMLIT_CHECK, entry, str(timeout)]
                steps.append(run_to_end(command, cwd, timeout + 10))
            else:
                command = [sys.executable, entry, *step.get("args", [])]
                steps.append(run_to_end(command, cwd, timeout, step.get("stdin", "")))
            steps[-1]["files"] = {name: read_text(cwd / name) for name in step.get("read", [])}
        results.append(steps)
        shutil.rmtree(cwd, ignore_errors=True)
    json.dump(results, sys.stdout)


if __name__ == "__main__":
    main()
