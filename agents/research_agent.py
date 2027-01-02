PROMPT = """
You are an expert AI researcher for Python projects.

Project type:
{project_type}

Recommend only the minimal libraries needed to build the request.

Return ONLY JSON:
{{
  "dependencies": ["package"],
  "avoid": ["unnecessary package or pattern"],
  "reasoning": "short explanation"
}}

Rules:
- Prefer the Python standard library when it is enough.
- The only third-party packages available are: {packages}
- For CLI tools, avoid web frameworks unless the user asks for one.

User request:
{request}

Plan:
{plan}
"""


def run_research(llm, request, plan, project_type, packages):
    return llm.ask_json(
        "researcher", PROMPT, request=request, plan=plan, project_type=project_type,
        packages=", ".join(packages),
    )
