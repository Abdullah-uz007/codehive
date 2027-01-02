import re
import sys
from fractions import Fraction

tokens = re.findall(r"'[^']*'|<=|>=|<>|[=<>(),*]|[^\s=<>(),'*]+", sys.argv[1])
position = 0
mentioned = []
FUNCTIONS = ("COUNT", "SUM", "AVG", "MIN", "MAX")


def peek(ahead=0):
    return tokens[position + ahead] if position + ahead < len(tokens) else ""


def take():
    global position
    position += 1
    return tokens[position - 1]


def keyword(*words):
    if [peek(i).upper() for i in range(len(words))] == list(words):
        for _ in words:
            take()
        return True
    return False


def expression():
    """A column as ("", name) or a function as (name, column)."""
    name = take()
    function = ""
    if name.upper() in FUNCTIONS and peek() == "(":
        function = name.upper()
        take()
        name = take()
        take()
    if name != "*":
        mentioned.append(name)
    return function, name


keyword("SELECT")
selected = []
while True:
    selected.append(expression())
    if not keyword(","):
        break
keyword("FROM")
with open(take(), encoding="utf-8") as f:
    header, *rows = [line.rstrip("\r\n").split(",") for line in f if line.strip()]
rows = [dict(zip(header, row)) for row in rows]

either = []
if keyword("WHERE"):
    either = [[]]
    while True:
        column = expression()[1]
        either[-1].append((column, take(), take()))
        if keyword("OR"):
            either.append([])
        elif not keyword("AND"):
            break
group_by = expression()[1] if keyword("GROUP", "BY") else None
order_by = []
if keyword("ORDER", "BY"):
    while True:
        what = expression()
        descending = keyword("DESC")
        keyword("ASC")
        order_by.append((what, descending))
        if not keyword(","):
            break
limit = int(take()) if keyword("LIMIT") else None

for name in mentioned:
    if name not in header:
        print(f"error: unknown column {name}")
        sys.exit(1)


def is_number(text):
    return re.fullmatch(r"-?\d+(\.\d+)?", text) is not None


def holds(row, column, operator, value):
    cell = row[column]
    if cell == "":
        return False
    if value.startswith("'"):
        a, b = cell, value[1:-1]
    elif is_number(cell):
        a, b = Fraction(cell), Fraction(value)
    else:
        return False
    return {"=": a == b, "<>": a != b, "<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b}[operator]


def rounded(number):
    cents = int(abs(number) * 100 + Fraction(1, 2))
    text = f"{cents // 100}.{cents % 100:02d}".rstrip("0").rstrip(".")
    return "-" + text if number < 0 and cents else text


def smallest_first(cells):
    return sorted(cells, key=Fraction if all(map(is_number, cells)) else str)


def value_of(what, group):
    """Return what to show and an exact value for sorting."""
    function, column = what
    if not function:
        return group[0][column], group[0][column]
    if column == "*":
        return str(len(group)), str(len(group))
    cells = [row[column] for row in group if row[column] != ""]
    if function == "COUNT":
        return str(len(cells)), str(len(cells))
    if not cells:
        return "", ""
    if function in ("MIN", "MAX"):
        cell = smallest_first(cells)[0 if function == "MIN" else -1]
        return cell, cell
    total = sum(map(Fraction, cells))
    exact = total if function == "SUM" else total / len(cells)
    return rounded(exact), exact


rows = [r for r in rows if not either or any(all(holds(r, *c) for c in both) for both in either)]
if group_by:
    groups = {}
    for row in rows:
        groups.setdefault(row[group_by], []).append(row)
    groups = list(groups.values())
elif any(function for function, _ in selected):
    groups = [rows]
else:
    groups = [[row] for row in rows]

for what, descending in reversed(order_by):
    keyed = [(value_of(what, group)[1], group) for group in groups]
    full = [pair for pair in keyed if pair[0] != ""]
    numbers = all(isinstance(v, Fraction) or is_number(v) for v, _ in full)
    full.sort(key=lambda pair: Fraction(pair[0]) if numbers else str(pair[0]), reverse=descending)
    groups = [group for _, group in full] + [group for v, group in keyed if v == ""]

if selected == [("", "*")]:
    selected = [("", name) for name in header]
print(",".join(f"{function}({name})" if function else name for function, name in selected))
for group in groups[:limit]:
    print(",".join(value_of(what, group)[0] for what in selected))
