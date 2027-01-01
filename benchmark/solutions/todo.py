import json
import sys
from pathlib import Path
path = Path("todo.json")
data = json.loads(path.read_text()) if path.exists() else {"next": 1, "items": {}}
items, command, rest = data["items"], sys.argv[1], sys.argv[2:]
if command == "add":
    items[str(data["next"])] = [" ".join(rest), False]
    print(f"Added {data['next']}: {' '.join(rest)}")
    data["next"] += 1
elif command == "list":
    for n, (text, done) in items.items():
        print(f"{n} [{'x' if done else ' '}] {text}")
    if not items:
        print("Nothing to do")
else:
    if rest[0] not in items:
        sys.exit(f"No item {rest[0]}")
    if command == "done":
        items[rest[0]][1] = True
        print("Done", rest[0])
    else:
        del items[rest[0]]
        print("Removed", rest[0])
path.write_text(json.dumps(data))
