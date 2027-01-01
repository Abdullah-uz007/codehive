import re
import sys
from datetime import date
def parse(text):
    try:
        if re.fullmatch(r"\d{4}-\d\d-\d\d", text):
            return date.fromisoformat(text)
    except ValueError:
        pass
    sys.exit(f"Invalid date: {text}")
first, second = map(parse, sys.argv[1:3])
n = (second - first).days
print(n, "day" if abs(n) == 1 else "days")
print(second.strftime("%A"))
