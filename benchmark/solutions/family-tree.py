import sys

people, questions = {}, []
for line in sys.stdin:
    words = line.replace(":", " ").split()
    if line.startswith("who is "):
        questions.append((words[2], words[4]))
    elif words:
        people[words[0]] = (words[1], words[2:])


def ancestors(name):
    """Return the smallest number of steps to every ancestor."""
    steps, todo = {}, [(name, 0)]
    while todo:
        person, count = todo.pop(0)
        if person not in steps:
            steps[person] = count
            todo += [(parent, count + 1) for parent in people[person][1]]
    return steps


def great(count, name):
    return "great-" * count + name


def relation(x, y, a, b):
    man = people[x][0] == "m"
    if a == 0:
        return ("father" if man else "mother") if b == 1 else great(b - 2, "grandfather" if man else "grandmother")
    if b == 0:
        return ("son" if man else "daughter") if a == 1 else great(a - 2, "grandson" if man else "granddaughter")
    if a == b == 1:
        mine, other = people[x][1], people[y][1]
        half = len(mine) == len(other) == 2 and len({*mine} & {*other}) == 1
        return ("half-" if half else "") + ("brother" if man else "sister")
    if a == 1:
        return great(b - 2, "uncle" if man else "aunt")
    if b == 1:
        return great(a - 2, "nephew" if man else "niece")
    name = ("first", "second", "third")[min(a, b) - 2] + " cousin"
    apart = abs(a - b)
    return name + ("" if not apart else {1: " once", 2: " twice"}.get(apart, f" {apart} times") + " removed")


for x, y in questions:
    if x == y:
        print(f"{x} and {y} are the same person")
        continue
    up_x, up_y = ancestors(x), ancestors(y)
    common = [(up_x[p] + up_y[p], up_x[p]) for p in up_x if p in up_y]
    if not common:
        print(f"{x} and {y} are not related")
        continue
    total, a = min(common)
    print(f"{x} is the {relation(x, y, a, total - a)} of {y}")
