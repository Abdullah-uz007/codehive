import sys

from orchestration.controller import DEFAULT_TYPE, PROJECT_TYPES, CodeHiveController


def main():
    print("Project types:")
    for index, project_type in enumerate(PROJECT_TYPES, 1):
        print(f"{index}. {project_type}")
    choice = input(f"Choose a project type [{DEFAULT_TYPE}]: ").strip()
    valid = choice.isdecimal() and 1 <= int(choice) <= len(PROJECT_TYPES)
    project_type = PROJECT_TYPES[int(choice) - 1] if valid else DEFAULT_TYPE

    request = input("What should it build? ").strip()
    if not request:
        sys.exit("Describe the project first.")
    try:
        result = CodeHiveController().run(request, project_type)
    except Exception as exc:
        sys.exit(f"CodeHive stopped: {exc}")

    execution = result["execution"]
    print(f"\nProject folder: {result['project_dir']}")
    print(f"Check: {execution['status']} after {len(result['fix_attempts'])} fix attempt(s)")
    if result["tests"]:
        rejected = sum(bool(t["rejected"]) for t in result["tests"])
        passed = sum(bool(t["passed"] and not t["rejected"]) for t in result["tests"])
        print(f"Tests: {passed} of {len(result['tests'])} passed, {rejected} rejected as wrong")
    if execution.get("error"):
        print(execution["error"])
    sys.exit(0 if execution["status"] == "passed" else 1)


if __name__ == "__main__":
    main()
