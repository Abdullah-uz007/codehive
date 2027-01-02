import json
import sys
from pathlib import Path

STORE = Path(".vcs")


def working():
    return {p.name: p.read_text(encoding="utf-8") for p in Path(".").glob("*.note") if p.is_file()}


def write(files):
    for name in working().keys() - files.keys():
        Path(name).unlink()
    for name, text in files.items():
        Path(name).write_text(text, encoding="utf-8")


def history(number):
    seen, todo = set(), [number]
    while todo:
        current = todo.pop()
        if current and current not in seen:
            seen.add(current)
            todo += data["commits"][current - 1]["parents"]
    return seen


def files_of(number):
    return data["commits"][number - 1]["files"] if number else {}


def differences():
    old, new = files_of(head), working()
    for name in sorted(old.keys() | new.keys()):
        if old.get(name) != new.get(name):
            yield ("new" if name not in old else "deleted" if name not in new else "changed"), name


def add_commit(message, files, parents):
    data["commits"].append({"message": message, "files": files, "parents": parents})
    data["branches"][data["current"]] = len(data["commits"])
    print("Commit", len(data["commits"]))


def merge(name):
    other = data["branches"][name]
    if other in history(head):
        print("Already up to date")
        return
    if head in history(other):
        data["branches"][data["current"]] = other
        write(files_of(other))
        print("Fast-forward to", other)
        return
    base = files_of(max(history(head) & history(other), default=0))
    ours, theirs = files_of(head), files_of(other)
    result, conflicts = {}, []
    for file in sorted(base.keys() | ours.keys() | theirs.keys()):
        b, o, t = base.get(file), ours.get(file), theirs.get(file)
        if o != t and b != o and b != t:
            conflicts.append(file)
        picked = t if b == o else o
        if picked is not None:
            result[file] = picked
    if conflicts:
        print("\n".join(f"Conflict: {file}" for file in conflicts))
        sys.exit(1)
    write(result)
    add_commit(f"Merge {name}", result, [head, other])


command, *rest = sys.argv[1:]
if command == "init":
    if STORE.exists():
        sys.exit("Already initialized")
    data = {"commits": [], "branches": {"main": 0}, "current": "main"}
    print("Initialized")
else:
    if not STORE.exists():
        sys.exit("Not initialized")
    data = json.loads(STORE.read_text(encoding="utf-8"))
    head = data["branches"][data["current"]]
    changes = list(differences())
    if command in ("switch", "merge"):
        if rest[0] not in data["branches"]:
            sys.exit("No such branch")
        if changes:
            sys.exit("Uncommitted changes")
    if command == "status":
        print("\n".join(f"{kind}: {name}" for kind, name in changes) or "clean")
    elif command == "commit":
        if not changes:
            sys.exit("Nothing to commit")
        add_commit(rest[0], working(), [head] if head else [])
    elif command == "log":
        for number in sorted(history(head), reverse=True):
            print(number, data["commits"][number - 1]["message"])
    elif command == "branch":
        if rest[0] in data["branches"]:
            sys.exit("Branch exists")
        data["branches"][rest[0]] = head
        print("Created", rest[0])
    elif command == "switch":
        data["current"] = rest[0]
        write(files_of(data["branches"][rest[0]]))
        print("On", rest[0])
    elif command == "merge":
        merge(rest[0])
STORE.write_text(json.dumps(data), encoding="utf-8")
