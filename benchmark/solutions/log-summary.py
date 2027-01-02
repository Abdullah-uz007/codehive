import re
import sys
from collections import Counter
levels, hours, bad = Counter(), Counter(), 0
for line in open(sys.argv[1], encoding="utf-8"):
    found = re.match(r"\d{4}-\d\d-\d\d (\d\d):\d\d:\d\d ([A-Z]+) \S", line)
    if found:
        hours[found[1]] += 1
        levels[found[2]] += 1
    elif line.strip():
        bad += 1
for level, count in sorted(levels.items(), key=lambda x: (-x[1], x[0])):
    print(f"{level}: {count}")
if hours:
    print("busiest hour:", min(hours, key=lambda h: (-hours[h], h)))
print("bad lines:", bad)
