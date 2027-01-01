import sys
def load(path):
    lines = (line.strip() for line in open(path, encoding="utf-8"))
    return dict(line.split("=", 1) for line in lines if line and line[0] != "#")
old, new = map(load, sys.argv[1:3])
changed = False
for key in sorted(old.keys() | new.keys()):
    if old.get(key) == new.get(key):
        continue
    changed = True
    if key not in old:
        print(f"+ {key}={new[key]}")
    elif key not in new:
        print(f"- {key}={old[key]}")
    else:
        print(f"~ {key}: {old[key]} -> {new[key]}")
if not changed:
    print("same")
sys.exit(1 if changed else 0)
