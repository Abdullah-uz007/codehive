import re
import sys
N, P = r"(0|[1-9][0-9]*)", r"(?:0|[1-9][0-9]*|[0-9]*[A-Za-z-][0-9A-Za-z-]*)"
good, skipped = [], 0
for line in map(str.strip, sys.stdin):
    found = re.fullmatch(rf"{N}\.{N}\.{N}(?:-({P}(?:\.{P})*))?", line)
    if found:
        *core, pre = found.groups()
        parts = [(0, int(p), "") if p.isdigit() else (1, 0, p) for p in (pre or "").split(".") if p]
        good.append((list(map(int, core)), pre is None, parts, line))
    elif line:
        skipped += 1
for item in sorted(good):
    print(item[3])
if skipped:
    print("skipped:", skipped)
