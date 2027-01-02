import math
import re
import sys
from fractions import Fraction

UNITS = {  # unit -> (family, size in the smallest unit)
    "tsp": ("spoon", 1), "tbsp": ("spoon", 3), "cup": ("spoon", 48),
    "g": ("weight", 1), "kg": ("weight", 1000), "ml": ("volume", 1), "l": ("volume", 1000),
}
with open(sys.argv[1], encoding="utf-8") as f:
    lines = [line.strip() for line in f if line.strip()]
factor = Fraction(int(sys.argv[2]), int(lines[0].split()[1]))

entries = {}  # (name, family) -> amount in the smallest unit, or None
for line in lines[1:]:
    words = line.split()
    amount = Fraction(0)
    while len(words) > 1 and re.fullmatch(r"\d+(/\d+)?", words[0]):
        amount += Fraction(words.pop(0))
    if not amount:
        entries[line, "name only", len(entries)] = None
        continue
    family, size = "pieces", 1
    if len(words) > 1 and words[0] in UNITS:
        family, size = UNITS[words.pop(0)]
    key = (" ".join(words), family)
    entries[key] = entries.get(key, 0) + amount * size * factor


def nearest(amount, step):
    return math.floor(amount / step + Fraction(1, 2)) * step


def mixed(amount):
    whole, rest = divmod(amount, 1)
    return " ".join(str(part) for part in (whole, rest) if part) or "0"


def show(amount, family):
    if family == "pieces":
        return mixed(math.ceil(amount * 2) * Fraction(1, 2))
    if family == "spoon":
        if amount >= 12:
            return mixed(nearest(amount / 48, Fraction(1, 4))) + " cup"
        if amount >= 3:
            return mixed(nearest(amount / 3, Fraction(1, 4))) + " tbsp"
        return mixed(max(nearest(amount, Fraction(1, 8)), Fraction(1, 8))) + " tsp"
    small, big = ("g", "kg") if family == "weight" else ("ml", "l")
    if amount >= 1000:
        hundredths = nearest(amount / 1000, Fraction(1, 100))
        return f"{float(hundredths):.2f}".rstrip("0").rstrip(".") + f" {big}"
    return f"{max(1, nearest(amount, 1))} {small}"


for (name, family, *_), amount in entries.items():
    print(name if amount is None else f"{show(amount, family)} {name}")
