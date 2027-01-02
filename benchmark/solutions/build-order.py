import sys
needs = {}
for line in sys.stdin:
    if line.strip():
        name, rest = line.split(":")
        needs.setdefault(name.strip(), set()).update(rest.split())
        for other in rest.split():
            needs.setdefault(other, set())
order = []
while len(order) < len(needs):
    ready = [n for n in needs if n not in order and needs[n] <= set(order)]
    if not ready:
        print("cycle")
        sys.exit(1)
    order.append(min(ready))
print("\n".join(order))
