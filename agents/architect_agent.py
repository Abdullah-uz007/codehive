PROMPT = """
You are a senior software architect.

Design a clean, minimal Python project architecture for this project type:
{project_type}

Return ONLY JSON:
{{
  "files": [
    {{
      "name": "file_name.py",
      "purpose": "what it does"
    }}
  ],
  "notes": ["important implementation note"]
}}

Rules:
- The entry file must be {entry_file}.
- Always include README.md and requirements.txt.
- Avoid circular imports.
- Avoid placeholder files that are not needed by the request.
- Keep the architecture small enough to be runnable.

User request:
{request}

Plan:
{plan}

Research:
{research}
"""


def run_architect(llm, request, plan, research, project_type, entry_file):
    return llm.ask_json(
        "architect", PROMPT, request=request, plan=plan, research=research,
        project_type=project_type, entry_file=entry_file,
    )
