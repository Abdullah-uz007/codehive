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


def run_fix_agent(llm, request, code, error, project_type, entry_file, packages):
    return llm.ask_json(
        "fixer", PROMPT, request=request, code=code, error=error, project_type=project_type,
        entry_file=entry_file, packages=", ".join(packages),
    )
