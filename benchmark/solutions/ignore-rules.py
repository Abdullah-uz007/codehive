import re
import sys

lines = sys.stdin.read().splitlines()
middle = lines.index("---")


def to_regex(pattern):
    """Translate a pattern that is compared with a whole path."""
    result = ""
    parts = pattern.split("/")
    for n, part in enumerate(parts):
        last = n == len(parts) - 1
        if part == "**":
            result += ".+" if last else "(?:[^/]+/)*"
            continue
        for char in part:
            result += {"*": "[^/]*", "?": "[^/]"}.get(char, re.escape(char))
        result += "" if last else "/"
    return re.compile(result)


rules = []
for number, line in enumerate(lines[:middle], 1):
    if not line.strip() or line.startswith("#"):
        continue
    back = line.startswith("!")
    pattern = line[1:] if back else line
    only_folders = pattern.endswith("/")
    pattern = pattern.rstrip("/") if only_folders else pattern
    whole = "/" in pattern
    rules.append((number, back, only_folders, whole, to_regex(pattern.removeprefix("/"))))


def ignored_by(path, is_folder):
    decision = None
    for number, back, only_folders, whole, regex in rules:
        if only_folders and not is_folder:
            continue
        if regex.fullmatch(path if whole else path.split("/")[-1]):
            decision = None if back else number
    return decision


for line in lines[middle + 1:]:
    names = line.rstrip("/").split("/")
    decision = None
    for depth in range(1, len(names) + 1):
        is_folder = depth < len(names) or line.endswith("/")
        decision = ignored_by("/".join(names[:depth]), is_folder)
        if decision:
            break
    print(f"{line}: ignored by {decision}" if decision else f"{line}: kept")
