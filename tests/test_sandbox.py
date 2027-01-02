"""Real containers: the bugs CodeHive used to have, and each limit of the sandbox."""
import pytest

from orchestration.controller import CodeHiveController
from tests.conftest import project

pytestmark = pytest.mark.docker


def run(sandbox, folder, code, steps=None, **extra):
    """Run main.py with this code and return the results of its steps."""
    (folder / "main.py").write_text(code, encoding="utf-8")
    return sandbox.run(folder, "main.py", [{"steps": steps or [{}], **extra}])[0]


# ---------------- bugs that used to be there ----------------


def test_a_program_that_finishes_normally_passes(make_controller, docker_sandbox):
    controller = make_controller(docker_sandbox, coder=[project(main="print(42)")])
    result = controller.run("print 42", "CLI Tool", strategy="single")
    assert result["execution"] == {"status": "passed", "stdout": "42\n"}
    assert result["fix_attempts"] == []


def test_a_bug_left_by_a_partial_fix_is_still_noticed(make_controller, docker_sandbox):
    controller = make_controller(
        docker_sandbox,
        coder=[project(main="from helper import f\nprint(f())", helper="def g(): return 1")],
        fixer=[
            project(helper="def f(): raise ValueError('still broken')"),
            project(helper="def f(): return 7"),
        ],
    )
    result = controller.run("anything", "CLI Tool", strategy="single")
    assert [a["status"] for a in result["fix_attempts"]] == ["failed", "passed"]
    assert "still broken" in result["fix_attempts"][1]["input_error"]
    assert result["execution"]["stdout"] == "7\n"


def test_an_endless_loop_fails(make_controller, docker_sandbox):
    controller = make_controller(
        docker_sandbox, coder=[project(main="while True: pass")], fixer=[project(main="print(1)")]
    )
    result = controller.run("anything", "CLI Tool", strategy="single")
    assert "did not finish within 5 seconds" in result["fix_attempts"][0]["input_error"]
    assert result["execution"]["status"] == "passed"


def test_the_example_run_reaches_the_program(make_controller, docker_sandbox):
    code = "import sys\nprint(sys.argv[1], input())"
    controller = make_controller(
        docker_sandbox, coder=[project(args=["hello"], stdin="world\n", main=code)]
    )
    result = controller.run("anything", "CLI Tool", strategy="single")
    assert result["execution"]["stdout"] == "hello world\n"


# ---------------- isolation ----------------


def test_no_network(docker_sandbox, tmp_path):
    code = "import socket\nsocket.create_connection(('1.1.1.1', 53), 2)"
    step = run(docker_sandbox, tmp_path, code)[0]
    assert step["exit_code"] == 1
    assert "unreachable" in step["stderr"]


def test_no_secrets_from_this_computer(docker_sandbox, tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-value-not-a-key")
    step = run(docker_sandbox, tmp_path, "import os\nprint(dict(os.environ))")[0]
    assert step["exit_code"] == 0
    assert "test-value-not-a-key" not in step["stdout"]
    assert "OPENAI" not in step["stdout"]


def test_programs_change_neither_the_system_nor_the_project_folder(docker_sandbox, tmp_path):
    code = (
        "for path in ('/harness/harness.py', '/etc/x', '/usr/x', '/var/tmp/x'):\n"
        "    try:\n        open(path, 'w'); print('WROTE', path)\n"
        "    except OSError: pass\n"
        "open('main.py', 'w').write('ok'); print(open('main.py').read())"
    )
    step = run(docker_sandbox, tmp_path, code)[0]
    assert step["stdout"] == "ok\n"
    assert (tmp_path / "main.py").read_text(encoding="utf-8") == code


def test_runs_without_root(docker_sandbox, tmp_path):
    assert run(docker_sandbox, tmp_path, "import os\nprint(os.getuid())")[0]["stdout"] == "1000\n"


def test_memory_is_limited(docker_sandbox, tmp_path):
    step = run(docker_sandbox, tmp_path, "x = bytearray(900 * 1024 * 1024)\nprint(len(x))")[0]
    assert step["exit_code"] == -9 or "MemoryError" in step["stderr"]


def test_processes_are_limited(docker_sandbox, tmp_path):
    code = (
        "import subprocess\nrunning = []\n"
        "try:\n    for _ in range(300): running.append(subprocess.Popen(['sleep', '30']))\n"
        "except OSError: print('limited')\nelse: print('unlimited')"
    )
    assert run(docker_sandbox, tmp_path, code)[0]["stdout"] == "limited\n"


def test_endless_output_cannot_flood_this_computer(docker_sandbox, tmp_path):
    step = run(docker_sandbox, tmp_path, "while True: print('x' * 1000)")[0]
    assert step["exit_code"] != 0
    assert 10_000 < len(step["stdout"]) < 25_000


def test_folders_and_special_characters_arrive_unchanged(docker_sandbox, tmp_path):
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "words.py").write_bytes("TEXT = 'é ک'\n".encode())
    code = "from pkg.words import TEXT\nprint(TEXT)"
    assert run(docker_sandbox, tmp_path, code)[0]["stdout"] == "é ک\n"


# ---------------- cases and steps ----------------


def test_steps_share_files_but_cases_do_not(docker_sandbox, tmp_path):
    (tmp_path / "main.py").write_text(
        "from pathlib import Path\np = Path('n.txt')\n"
        "n = int(p.read_text()) + 1 if p.exists() else 1\np.write_text(str(n))\nprint(n)"
    )
    cases = [{"steps": [{}, {}]}, {"steps": [{}]}, {"files": {"n.txt": "9"}, "steps": [{}]}]
    results = docker_sandbox.run(tmp_path, "main.py", cases)
    assert [[s["stdout"].strip() for s in case] for case in results] == [["1", "2"], ["1"], ["10"]]


def test_steps_can_change_and_read_files(docker_sandbox, tmp_path):
    code = "import os\nprint(sorted(f for f in os.listdir() if f.endswith('.txt')))"
    steps = [
        {"files": {"a.txt": "1", "b.txt": "2"}, "read": ["a.txt"]},
        {"remove": ["a.*", "nothing"], "read": ["a.txt", "b.txt"]},
    ]
    first, second = run(docker_sandbox, tmp_path, code, steps)
    assert (first["stdout"], first["files"]) == ("['a.txt', 'b.txt']\n", {"a.txt": "1"})
    assert (second["stdout"], second["files"]) == ("['b.txt']\n", {"a.txt": None, "b.txt": "2"})


# ---------------- web apps ----------------

FLASK = """
from flask import Flask
app = Flask(__name__)
@app.get("/")
def home():
    BODY
if __name__ == "__main__":
    app.run(port=5000)
"""


@pytest.mark.parametrize("code, status, message", [
    (FLASK.replace("BODY", "return 'hi'"), "passed", None),
    (FLASK.replace('"/"', '"/items"').replace("BODY", "return 'hi'"), "passed", None),
    (FLASK.replace("BODY", "return 1 / 0"), "failed", "HTTP status 500"),
    (FLASK.replace("app.run(port=5000)", "pass").replace("BODY", "return 'hi'"), "failed",
     "stopped before answering"),
])
def test_flask_projects(make_controller, docker_sandbox, code, status, message):
    controller = make_controller(docker_sandbox, coder=[project(app=code)])
    result = controller.generate("anything", "Flask API", "single")
    outcome = controller.check(result)
    assert outcome["status"] == status
    if message:
        assert message in outcome["error"]


@pytest.mark.parametrize("code, status", [
    ("import streamlit as st\nst.title('hi')", "passed"),
    ("import streamlit as st\nst.write(1 / 0)", "failed"),
])
def test_streamlit_projects(make_controller, docker_sandbox, code, status):
    controller: CodeHiveController = make_controller(docker_sandbox, coder=[project(app=code)])
    outcome = controller.check(controller.generate("anything", "Streamlit App", "single"))
    assert outcome["status"] == status
    if status == "failed":
        assert "division by zero" in outcome["error"]
