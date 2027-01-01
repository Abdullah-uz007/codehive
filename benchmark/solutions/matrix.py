import re
import sys
a, b = ([list(map(int, row.split())) for row in block.splitlines()]
        for block in re.split(r"\n\s*\n", sys.stdin.read().strip()))
if any(len(row) != len(m[0]) for m in (a, b) for row in m):
    print("Invalid matrix")
    sys.exit(2)
if len(a[0]) != len(b):
    print(f"Cannot multiply {len(a)}x{len(a[0])} by {len(b)}x{len(b[0])}")
    sys.exit(1)
for row in a:
    print(*(sum(x * y for x, y in zip(row, column)) for column in zip(*b)))
