import re
import sys
from fractions import Fraction

# An expression is a dictionary: variable -> factor, and "" -> constant.


def combine(a, b, factor):
    return {k: a.get(k, Fraction(0)) + factor * b.get(k, Fraction(0)) for k in {*a, *b}}


def multiply(a, b):
    if any(v for k, v in a.items() if k):
        a, b = b, a
    factor = a.get("", Fraction(0))
    return {k: v * factor for k, v in {**{k: Fraction(0) for k in a}, **b}.items()}


class Parser:
    def __init__(self, text):
        self.tokens = re.findall(r"\d+(?:\.\d+)?|[a-z]|[-+*/()]", text)

    def peek(self):
        return self.tokens[0] if self.tokens else ""

    def sum(self):
        value = self.product()
        while self.peek() in ("+", "-"):
            sign = 1 if self.tokens.pop(0) == "+" else -1
            value = combine(value, self.product(), sign)
        return value

    def product(self):
        value = self.factor()
        while True:
            if self.peek() == "*":
                self.tokens.pop(0)
                value = multiply(value, self.factor())
            elif self.peek() == "/":
                self.tokens.pop(0)
                divisor = self.factor().get("", Fraction(0))
                value = {k: v / divisor for k, v in value.items()}
            elif self.peek() == "(" or self.peek().isalpha():
                value = multiply(value, self.factor())
            else:
                return value

    def factor(self):
        token = self.tokens.pop(0)
        if token == "-":
            return {k: -v for k, v in self.factor().items()}
        if token == "(":
            value = self.sum()
            self.tokens.pop(0)
            return value
        return {token: Fraction(1)} if token.isalpha() else {"": Fraction(token)}


text = sys.stdin.read()
names = sorted(set(re.findall(r"[a-z]", text)))
rows = []
for line in text.splitlines():
    if line.strip():
        left, right = line.split("=")
        row = combine(Parser(left).sum(), Parser(right).sum(), -1)
        rows.append([row.get(n, Fraction(0)) for n in names] + [-row.get("", Fraction(0))])

pivots = []
for column in range(len(names)):
    top = len(pivots)
    chosen = next((r for r in range(top, len(rows)) if rows[r][column]), None)
    if chosen is None:
        continue
    rows[top], rows[chosen] = rows[chosen], rows[top]
    rows[top] = [v / rows[top][column] for v in rows[top]]
    for r in range(len(rows)):
        if r != top and rows[r][column]:
            rows[r] = [a - rows[r][column] * b for a, b in zip(rows[r], rows[top])]
    pivots.append(column)

if any(row[-1] and not any(row[:-1]) for row in rows):
    print("no solution")
else:
    for column, name in enumerate(names):
        known = column in pivots and sum(v != 0 for v in rows[pivots.index(column)][:-1]) == 1
        print(f"{name} = {rows[pivots.index(column)][-1] if known else 'any'}")
