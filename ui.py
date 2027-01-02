import json
import shlex

import streamlit as st

from orchestration.controller import DEFAULT_TYPE, PROJECT_TYPES, CodeHiveController

STRATEGY_NAMES = {"single": "One prompt", "agents": "Five agents"}  # the first one is preselected

st.set_page_config(page_title="CodeHive", page_icon="🐝", layout="wide")
st.title("CodeHive")
st.caption("Describe a small Python project. CodeHive writes it, runs it in a sandbox and repairs it.")


def show_status(result):
    execution = result["execution"]
    fixes = len(result["fix_attempts"])
    tests = [t for t in result["tests"] if not t["rejected"]]
    if execution["status"] == "passed":
        checked = f"ran and passed {len(tests)} test(s)" if tests else "ran without errors"
        st.success(f"The project {checked} after {fixes} fix attempt(s).")
    elif execution["status"] == "failed":
        st.error(f"The project failed its check after {fixes} fix attempt(s).")
    else:
        st.warning("The project was generated but not checked.")
    if execution.get("error"):
        st.code(execution["error"], language="text")


def show_files(code):
    for file in code["files"]:
        with st.expander(file["name"], expanded=file["name"] in ("main.py", "app.py")):
            language = "python" if file["name"].endswith(".py") else "text"
            st.code(file["code"], language=language)


def show_check(result):
    if result["project_type"] not in ("Flask API", "Streamlit App"):
        run = result["code"]["example_run"]
        st.write("Example run")
        st.code(shlex.join(["python", "main.py", *run["args"]]), language="bash")
        if run["stdin"]:
            st.write("Typed input")
            st.code(run["stdin"], language="text")
    if result["execution"].get("stdout"):
        st.write("Output")
        st.code(result["execution"]["stdout"], language="text")
    if result["tests"]:
        st.write("Tests written from your request")
        st.caption("The tester never sees the program. Its tests can be wrong, so the fixer can reject them.")
    for number, test in enumerate(result["tests"], 1):
        status = "rejected" if test["rejected"] else "passed" if test["passed"] else "failed"
        with st.expander(f"Test {number}: {test['name']} ({status})"):
            if test["rejected"]:
                st.write("Why the fixer rejected it")
                st.code(test["rejected"], language="text")
            st.json(test["steps"])
    for attempt in result["fix_attempts"]:
        with st.expander(f"Fix attempt {attempt['number']}: {attempt['status']}"):
            st.write("What the fixer was told")
            st.code(attempt["input_error"], language="text")
            if attempt.get("error"):
                st.write(attempt["error"])


with st.sidebar:
    st.header("Settings")
    project_type = st.selectbox(
        "Project type", PROJECT_TYPES, index=PROJECT_TYPES.index(DEFAULT_TYPE)
    )
    strategy = st.radio("Written by", list(STRATEGY_NAMES), format_func=STRATEGY_NAMES.get)
    st.caption("Generated code only runs in a Docker container without internet access.")

request = st.text_area("What should it build?", height=130)

if st.button("Build it", type="primary"):
    st.session_state.result = st.session_state.error = None
    if not request.strip():
        st.session_state.error = "Describe the project first."
    else:
        with st.spinner("Writing and checking the project..."):
            try:
                st.session_state.result = CodeHiveController().run(
                    request.strip(), project_type, strategy
                )
            except Exception as exc:
                st.session_state.error = f"CodeHive stopped: {exc}"

if st.session_state.get("error"):
    st.error(st.session_state.error)

result = st.session_state.get("result")
if result:
    show_status(result)
    usage = result["usage"]
    st.caption(
        f"{result['project_dir']} · {usage['model']} · {usage['calls']} model calls · "
        f"{usage['input_tokens'] + usage['output_tokens']:,} tokens"
    )
    files, check, agents, raw = st.tabs(["Files", "Check and fixes", "Agents", "Raw"])
    with files:
        show_files(result["code"])
    with check:
        show_check(result)
    with agents:
        for name in ("plan", "research", "architecture"):
            if result[name] is not None:
                st.subheader(name.capitalize())
                st.json(result[name])
    with raw:
        st.code(json.dumps(result, indent=2), language="json")
