import json
import re
import sys

with open(sys.argv[1], encoding="utf-8") as f:
    template = f.read()
with open(sys.argv[2], encoding="utf-8") as f:
    data = json.load(f)
MISSING = object()


def fail(line, message):
    print(f"error: line {line}: {message}")
    sys.exit(1)


def tokens():
    """Yield (line, is_tag, text), without the lines that only have a block or comment tag."""
    alone = re.compile(r"[ \t]*\{\{\s*((?:#if|#each)\s[^}]*|else|/if|/each|![^}]*)\}\}[ \t]*\n?")
    for number, line in enumerate(template.splitlines(keepends=True), 1):
        match = alone.fullmatch(line)
        if match:
            yield number, True, match.group(1).strip()
            continue
        for n, part in enumerate(re.split(r"\{\{(.*?)\}\}", line)):
            if n % 2 or part:
                yield number, bool(n % 2), part


class Block:
    def __init__(self, kind="", path="", line=0):
        self.kind, self.path, self.line = kind, path, line
        self.parts, self.other = [], None

    def add(self, item):
        (self.parts if self.other is None else self.other).append(item)


root = Block()
stack = [root]
for number, is_tag, text in tokens():
    tag = text.strip()
    if not is_tag:
        stack[-1].add(text)
    elif tag.startswith("!"):
        continue
    elif tag.startswith("#"):
        kind, path = tag[1:].split(None, 1)
        block = Block(kind, path.strip(), number)
        stack[-1].add(block)
        stack.append(block)
    elif tag == "else":
        if stack[-1].kind != "if" or stack[-1].other is not None:
            fail(number, "unexpected else")
        stack[-1].other = []
    elif tag in ("/if", "/each"):
        if stack[-1].kind != tag[1:]:
            fail(number, f"unexpected {tag}")
        stack.pop()
    else:
        stack[-1].add(("value", text))
if len(stack) > 1:
    fail(stack[-1].line, f"#{stack[-1].kind} is not closed")


def step(value, name):
    if isinstance(value, dict):
        return value.get(name, MISSING)
    if isinstance(value, list) and name.isdigit() and int(name) < len(value):
        return value[int(name)]
    return MISSING


def look_up(path, scopes):
    first, *rest = path.split(".")
    if first == "this":
        value = scopes[-1][0]
    elif first == "@index":
        value = scopes[-1][1]
    else:
        value = MISSING
        for item, _ in reversed(scopes):
            if isinstance(item, dict) and first in item:
                value = item[first]
                break
    for name in rest:
        value = step(value, name)
    return value


def as_text(value):
    if value is MISSING or value is None:
        return ""
    return value if isinstance(value, str) else json.dumps(value)


def show(tag, scopes):
    path, *filters = tag.split("|")
    value, raw = look_up(path.strip(), scopes), False
    for item in filters:
        name, _, text = item.partition(":")
        name = name.strip()
        if name == "upper":
            value = as_text(value).upper()
        elif name == "lower":
            value = as_text(value).lower()
        elif name == "len":
            value = len(value)
        elif name == "join":
            value = text.join(map(as_text, value))
        elif name == "default":
            value = text if value is MISSING or value is None or value == "" else value
        elif name == "raw":
            raw = True
    result = as_text(value)
    if raw:
        return result
    return result.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def render(parts, scopes):
    out = []
    for part in parts:
        if isinstance(part, str):
            out.append(part)
        elif isinstance(part, tuple):
            out.append(show(part[1], scopes))
        elif part.kind == "if":
            value = look_up(part.path, scopes)
            yes = value is not MISSING and bool(value)
            out.append(render(part.parts if yes else part.other or [], scopes))
        else:
            items = look_up(part.path, scopes)
            for number, item in enumerate(items if isinstance(items, list) else [], 1):
                out.append(render(part.parts, [*scopes, (item, number)]))
    return "".join(out)


sys.stdout.write(render(root.parts, [(data, 0)]))
