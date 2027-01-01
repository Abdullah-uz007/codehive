import csv
import sys
rows = [[c.replace("|", "\\|") for c in row] for row in csv.reader(sys.stdin) if row]
def number(text):
    try:
        return float(text) is not None
    except ValueError:
        return False
widths = [max(3, *map(len, column)) for column in zip(*rows)]
right = [len(rows) > 1 and all(map(number, column[1:])) for column in zip(*rows)]
def show(row):
    cells = (c.rjust(w) if r else c.ljust(w) for c, w, r in zip(row, widths, right))
    print("| " + " | ".join(cells) + " |")
show(rows[0])
show(["-" * (w - 1) + ":" if r else "-" * w for w, r in zip(widths, right)])
for row in rows[1:]:
    show(row)
