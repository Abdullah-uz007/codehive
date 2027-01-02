import json
import operator
import re
import sys

COMPARE = {"==": operator.eq, "!=": operator.ne, "<": operator.lt, "<=": operator.le,
           ">": operator.gt, ">=": operator.ge}


def number(version):
    return tuple(map(int, version.split(".")))


def allows(constraint, version):
    for condition in filter(None, (c.strip() for c in constraint.split(","))):
        sign, text = re.fullmatch(r"(==|!=|<=|>=|<|>|\^)\s*(.+)", condition).groups()
        wanted = number(text)
        if sign == "^":
            same = 1 if wanted[0] else 2
            if version < wanted or version[:same] != wanted[:same]:
                return False
        elif not COMPARE[sign](version, wanted):
            return False
    return True


def solutions(chosen, constraints):
    """Yield every valid choice. constraints is a list of (package, constraint)."""
    if any(p in chosen and not allows(c, chosen[p]) for p, c in constraints):
        return
    missing = next((p for p, _ in constraints if p not in chosen), None)
    if missing is None:
        yield chosen
        return
    for version, needs in registry.get(missing, {}).items():
        yield from solutions({**chosen, missing: number(version)}, constraints + list(needs.items()))


def quality(solution):
    others = sorted(set(registry) - set(required))
    return ([solution[p] for p in required],
            [(0, solution[p]) if p in solution else (1, ()) for p in others])


with open(sys.argv[1], encoding="utf-8") as f:
    registry = json.load(f)
wishes = [tuple((text.split(None, 1) + [""])[:2]) for text in sys.argv[2:]]
required = list(dict.fromkeys(name for name, _ in wishes))
best = max(solutions({}, wishes), key=quality, default=None)
if best is None:
    print("No solution")
    sys.exit(1)
for name in sorted(best):
    print(name, ".".join(map(str, best[name])))
