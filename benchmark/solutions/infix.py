import re
import sys
def evaluate(text):
    tokens = re.findall(r"\d+\.?\d*|\.\d+|\S", text) + [None]
    at = 0
    def take():
        nonlocal at
        at += 1
        return tokens[at - 1]
    def atom():
        token = take()
        if token == "-":
            return -atom()
        if token == "(":
            value = add()
            if take() != ")":
                raise ValueError
            return value
        return float(token or "x")
    def multiply():
        value = atom()
        while tokens[at] in ("*", "/"):
            value = value * atom() if take() == "*" else value / atom()
        return value
    def add():
        value = multiply()
        while tokens[at] in ("+", "-"):
            value = value + multiply() if take() == "+" else value - multiply()
        return value
    answer = add()
    if tokens[at] is not None:
        raise ValueError
    return answer
try:
    print(f"{evaluate(sys.argv[1]):.6f}".rstrip("0").rstrip("."))
except (ValueError, ZeroDivisionError):
    print("error")
    sys.exit(1)
