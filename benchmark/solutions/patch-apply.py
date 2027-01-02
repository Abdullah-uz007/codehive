import os
import sys

parts = []  # [kind, name, hunks or new lines]
with open(sys.argv[1], encoding="utf-8") as f:
    for line in f.read().splitlines():
        if line[:1] in (" ", "-", "+"):
            target = parts[-1][2]
            (target[-1][1] if parts[-1][0] == "file" else target).append(line)
        elif line.startswith("at "):
            parts[-1][2].append((int(line[3:]), []))
        elif line.strip():
            kind, name = line.split(" ", 1)
            parts.append([kind, name.strip(), []])


def write(name, lines):
    with open(name, "w", encoding="utf-8", newline="\n") as f:
        f.write("".join(line + "\n" for line in lines))


def change(name, hunks):
    with open(name, encoding="utf-8") as f:
        text = f.read().splitlines()
    moved = 0
    for number, (place, lines) in enumerate(hunks, 1):
        old = [line[1:] for line in lines if line[0] in " -"]
        new = [line[1:] for line in lines if line[0] in " +"]
        wanted = place + moved - 1
        if old:
            found = [i for i in range(len(text) - len(old) + 1) if text[i:i + len(old)] == old]
            if not found:
                return f"hunk {number} failed"
            wanted = min(found, key=lambda i: (abs(i - wanted), i))
        else:
            wanted = min(wanted, len(text))
        text[wanted:wanted + len(old)] = new
        moved += len(new) - len(old)
    write(name, text)
    return "changed"


problems = False
for kind, name, content in parts:
    exists = os.path.exists(name)
    if kind == "new":
        result = "already exists" if exists else "created"
        if not exists:
            write(name, [line[1:] for line in content])
    elif not exists:
        result = "not found"
    elif kind == "delete":
        os.remove(name)
        result = "deleted"
    else:
        result = change(name, content)
    problems |= result not in ("changed", "created", "deleted")
    print(f"{name}: {result}")
sys.exit(1 if problems else 0)
