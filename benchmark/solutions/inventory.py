import json
import sys
from pathlib import Path
path = Path("stock.json")
stock = json.loads(path.read_text()) if path.exists() else {}
command, *rest = sys.argv[1:]
if command == "low":
    for item in sorted(stock):
        if stock[item] < int(rest[0]):
            print(f"{item}: {stock[item]}")
else:
    item, text = rest
    if not (text.isascii() and text.isdigit() and int(text) > 0):
        print("Invalid quantity", file=sys.stderr)
        sys.exit(2)
    have = stock.get(item, 0)
    if command == "out" and int(text) > have:
        sys.exit(f"Only {have} of {item} left")
    stock[item] = have + int(text) * (1 if command == "in" else -1)
    path.write_text(json.dumps(stock))
    print(f"{item}: {stock[item]}")
