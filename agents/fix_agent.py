from agents.code_agent import OUTPUT_RULES

PROMPT = """
You are a senior Python debugger.

This generated project failed its check. Project type:
{project_type}

Fix only what is necessary to make it work and to meet the user's request. Return the
files you changed, each with its full new content. Files you leave out stay as they are.
If the program is right and only the example run was wrong, return a corrected
"example_run" and an empty "files" list.
""" + OUTPUT_RULES + """
User request:
{request}

Current project:
{code}

What went wrong:
{error}
"""

WRONG_ANSWERS_PROMPT = """
You are a senior Python debugger.

This generated program runs, but it fails some tests. The tests were written from the user's
request by a tester who never saw the program. Testers make mistakes too, so a failed test doesn't
prove that the program is wrong. The user's request decides.

Start with "verdicts". For every failed test, work out from the request, rule by rule, what the
program should print. Only then compare that with the test's answer and the program's output, and
say which of the two is wrong:
- "program": correct the cause in the program. Never write code for one particular test input.
- "test": the test contradicts the request, or the request leaves the point open. Don't change the
  program because of this test.

Return the files you changed, each with its full new content. Files you leave out stay as they
are. If only tests are wrong, return an empty "files" list.
""" + OUTPUT_RULES + """
Put this key before "files" in your answer:
  "verdicts": [{{"test": 1, "working": "the rules and the calculation", "wrong": "program"}}]

User request:
{request}

Current project:
{code}

Failed tests:
{error}
"""


def run_fix_agent(
    llm, request, code, error, project_type, entry_file, packages, wrong_answers=False
):
    """Repair a program that stops with an error or, with wrong_answers, one that fails its tests."""
    return llm.ask_json(
        "fixer", WRONG_ANSWERS_PROMPT if wrong_answers else PROMPT, request=request, code=code, error=error, project_type=project_type,
        entry_file=entry_file, packages=", ".join(packages),
    )
