from pathlib import Path

from streamlit.testing.v1 import AppTest

import orchestration.controller as controller

UI = str(Path(__file__).resolve().parent.parent / "ui.py")
RESULT = {
    "project_type": "CLI Tool", "strategy": "agents", "project_dir": "somewhere",
    "plan": {"steps": ["one"]}, "research": {}, "architecture": {},
    "code": {
        "files": [{"name": "main.py", "code": "print(1)"}, {"name": "README.md", "code": "hi"}],
        "example_run": {"args": ["a b"], "stdin": ""},
    },
    "tests": [],
    "usage": {"model": "fake", "calls": 5, "input_tokens": 1, "output_tokens": 2},
}


def press_run(monkeypatch, result=None, error=None):
    class FakeController:
        def run(self, request, project_type, strategy):
            if error:
                raise error
            return result

    monkeypatch.setattr(controller, "CodeHiveController", FakeController)
    app = AppTest.from_file(UI, default_timeout=20).run()
    app.text_area[0].input("make something").run()
    app.button[0].click().run()
    assert not app.exception
    return app


def test_a_failed_project_is_shown_as_failed(monkeypatch):
    result = RESULT | {
        "execution": {"status": "failed", "error": "it broke"},
        "fix_attempts": [{"number": 1, "input_error": "e", "status": "failed"}],
    }
    app = press_run(monkeypatch, result)
    assert "failed" in app.error[0].value
    assert not app.success


def test_an_unchecked_project_is_not_shown_as_a_success(monkeypatch):
    result = RESULT | {
        "execution": {"status": "unchecked", "error": "Docker isn't running."}, "fix_attempts": [],
    }
    app = press_run(monkeypatch, result)
    assert "not checked" in app.warning[0].value
    assert not app.success


def test_written_tests_are_shown_with_their_status(monkeypatch):
    test = {"name": "adds", "steps": [], "passed": True, "rejected": None}
    result = RESULT | {
        "execution": {"status": "passed", "stdout": "3"}, "fix_attempts": [],
        "tests": [test, test | {"name": "odd", "passed": False, "rejected": "not in the request"}],
    }
    app = press_run(monkeypatch, result)
    assert "passed 1 test(s)" in app.success[0].value
    labels = [e.label for e in app.expander]
    assert "Test 1: adds (passed)" in labels and "Test 2: odd (rejected)" in labels


def test_one_prompt_is_preselected(monkeypatch):
    app = press_run(monkeypatch, error=RuntimeError("stop here"))
    assert app.radio[0].value == "single"


def test_errors_are_readable(monkeypatch):
    app = press_run(monkeypatch, error=RuntimeError("OPENAI_API_KEY is not set."))
    assert "OPENAI_API_KEY is not set." in app.error[0].value
