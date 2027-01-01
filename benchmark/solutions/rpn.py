import operator
import sys
OPS = {"+": operator.add, "-": operator.sub, "*": operator.mul, "/": operator.truediv, "^": operator.pow}
def solve(line):
    stack = []
    for token in line.split():
        if token in OPS:
            b, a = stack.pop(), stack.pop()
            stack.append(OPS[token](a, b))
        else:
            stack.append(float(token))
    (answer,) = stack
    return f"{answer:.4f}".rstrip("0").rstrip(".")
for line in sys.stdin:
    if line.strip():
        try:
            print(solve(line))
        except ZeroDivisionError:
            print("error: division by zero")
        except (ValueError, IndexError, TypeError, OverflowError):
            print("error: invalid expression")
