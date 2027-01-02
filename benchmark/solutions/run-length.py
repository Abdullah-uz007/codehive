import re
import sys
from itertools import groupby
text = sys.stdin.readline().rstrip("\n")
if sys.argv[1] == "encode":
    print("".join(f"{len(list(g))}{'\\' if c.isdigit() or c == '\\' else ''}{c}" for c, g in groupby(text)))
elif re.fullmatch(r"([1-9][0-9]*(\\[0-9\\]|[^0-9\\]))*", text):
    print("".join(c[-1] * int(n) for n, c in re.findall(r"([0-9]+)(\\.|[^0-9\\])", text)))
else:
    sys.exit("Invalid")
