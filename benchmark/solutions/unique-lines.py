import sys
seen = {}
for line in map(str.strip, sys.stdin):
    if line:
        seen.setdefault(line.lower(), [line, 0])[1] += 1
for line, count in seen.values():
    print(f"{line}\t{count}")
