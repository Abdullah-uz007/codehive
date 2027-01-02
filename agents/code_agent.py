# Shared with the fixer, so both agents answer in the same format.
OUTPUT_RULES = """
Rules:
- Return ONLY valid JSON, with no explanation around it.
- The entry file must be {entry_file}.
- The only third-party packages available are: {packages}. There is no internet access.
- A Flask app must listen on 127.0.0.1 port 5000 when {entry_file} is run, without debug
  mode or the reloader.
- Avoid circular imports and placeholder modules.
- "example_run" is one realistic way to run the program that should finish with exit
  code 0. It is used to check that the program works. Give the command-line arguments
  and the text to type on standard input, or leave them empty if none are needed.
  If the example reads a file, add that file to the project.

Output format:
{{
  "files": [
    {{
      "name": "{entry_file}",
      "code": "print('hello')"
    }}
  ],
  "example_run": {{"args": [], "stdin": ""}}
}}
"""

PROMPT = """
You are a senior Python developer.

Generate clean, runnable code for this project type:
{project_type}

Follow the user's request exactly, including names, formats, messages and exit codes.
Include requirements.txt with only the necessary packages, and README.md with short run
instructions.
""" + OUTPUT_RULES + """
User request:
{request}

Design notes from the earlier agents (the user request wins if they disagree):
{design}
"""


def run_code_agent(llm, request, design, project_type, entry_file, packages):
    return llm.ask_json(
        "coder", PROMPT, request=request, design=design or "none", project_type=project_type,
        entry_file=entry_file, packages=", ".join(packages),
    )
