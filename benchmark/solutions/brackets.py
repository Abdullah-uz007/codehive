import sys
def problem(text):
    stack, quoted, line, column = [], False, 1, 0
    for c in text:
        column += 1
        if c == "\n":
            line, column = line + 1, 0
        elif c == '"':
            quoted = not quoted
        elif not quoted and c in "([{":
            stack.append((c, line, column))
        elif not quoted and c in ")]}":
            if not stack or stack.pop()[0] + c not in ("()", "[]", "{}"):
                return line, column
    return stack[-1][1:] if stack else None
found = problem(sys.stdin.read())
print("error at line {}, column {}".format(*found) if found else "ok")
sys.exit(1 if found else 0)
