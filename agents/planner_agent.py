PROMPT = """
You are an expert AI planner.

Break the user's request into a practical implementation plan for this project type:
{project_type}

Return ONLY valid JSON in this format:
{{
  "summary": "one sentence summary",
  "steps": ["step 1", "step 2", "step 3"],
  "acceptance_criteria": ["criterion 1", "criterion 2"]
}}

Rules:
- Turn every requirement in the request into an acceptance criterion. Keep exact
  names, formats, messages and exit codes word for word.
- Keep the plan focused and buildable.
- Avoid unnecessary features and dependencies.

User request:
{request}
"""


def run_planner(llm, request, project_type):
    return llm.ask_json("planner", PROMPT, request=request, project_type=project_type)
