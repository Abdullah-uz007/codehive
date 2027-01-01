import re
import sys
command, text = sys.argv[1:3]
pages = set()
for part in text.split(","):
    found = re.fullmatch(r"\s*([0-9]+)\s*(?:-\s*([0-9]+)\s*)?", part)
    if not found:
        sys.exit("Invalid")
    first, last = int(found[1]), int(found[2] or found[1])
    if first < 1 or last < first or command == "compress" and found[2]:
        sys.exit("Invalid")
    pages.update(range(first, last + 1))
runs = []
for page in sorted(pages):
    if runs and page == runs[-1][-1] + 1:
        runs[-1].append(page)
    else:
        runs.append([page])
if command == "expand":
    print(",".join(map(str, sorted(pages))))
else:
    print(",".join(f"{r[0]}-{r[-1]}" if len(r) > 2 else ",".join(map(str, r)) for r in runs))
