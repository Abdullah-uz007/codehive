import re
import sys
meetings = []
for line in map(str.strip, sys.stdin):
    if not line:
        continue
    found = re.fullmatch(r"([01]\d|2[0-3]):([0-5]\d)-([01]\d|2[0-3]):([0-5]\d)", line)
    if found:
        a, b, c, d = map(int, found.groups())
        if a * 60 + b < c * 60 + d:
            meetings.append([a * 60 + b, c * 60 + d])
            continue
    sys.exit(f"Invalid: {line}")
merged = []
for start, end in sorted(meetings):
    if merged and start <= merged[-1][1]:
        merged[-1][1] = max(merged[-1][1], end)
    else:
        merged.append([start, end])
for s, e in merged:
    print(f"{s // 60:02}:{s % 60:02}-{e // 60:02}:{e % 60:02}")
busy = sum(max(0, min(e, 1020) - max(s, 540)) for s, e in merged)
print(f"free: {480 - busy} minutes")
