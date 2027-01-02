PROMPT = """
You are a careful software tester.

Someone else will write a command-line program from the user's request below. Write tests for it
without seeing it. Each test runs the program and compares its exit code and everything it prints
to standard output with your answer. A wrong answer does harm, because a correct program may then
be changed to match it.

Rules:
- Return ONLY valid JSON, with no explanation around it.
- Write up to {max_tests} tests. Together they should cover every rule in the request, above all
  the rules that are easy to misread or that affect each other, the limits, and the errors.
- Test only what the request settles. If it doesn't give the exact wording or format of some
  output, don't test that output. If nothing can be tested exactly, return an empty list.
- Keep the inputs small enough to work out every answer by hand.
- Fill in "working" first: go through the rules that apply, one by one, and calculate the answer.
  Only then write "stdout".
- "stdout" is the complete output of that step. Messages that go to standard error don't belong
  in it. Spaces at the end of a line and blank lines at the end don't matter.
- Every test starts in a new folder that contains only the program. The steps of one test run one
  after the other in the same folder, which is useful when the program saves data. Most tests need
  only one step.
- "files" are text files that are written just before the step runs.

Output format:
{{
  "tests": [
    {{
      "name": "what this test checks",
      "steps": [
        {{
          "files": {{"input.txt": "first line\\nsecond line\\n"}},
          "args": ["input.txt"],
          "stdin": "",
          "working": "the rules that apply and the calculation",
          "stdout": "2 lines",
          "exit_code": 0
        }}
      ]
    }}
  ]
}}

User request:
{request}
"""


def run_tester(llm, request, max_tests):
    return llm.ask_json("tester", PROMPT, request=request, max_tests=max_tests)
