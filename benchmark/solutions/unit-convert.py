import re
import sys
from fractions import Fraction


class Unknown(Exception):
    pass


definitions, questions = {}, []
for line in sys.stdin:
    words = line.split()
    if not words:
        continue
    if words[0] == "base":
        definitions[words[1]] = None
    elif words[0] == "unit":
        definitions[words[1]] = (Fraction(words[3]), words[4])
    else:
        questions.append(words)


def measure(units):
    """Return the factor and the powers of the basic units."""
    factor, powers = Fraction(1), {}
    for sign, name, power in re.findall(r"(^|[*/])([^*/^]+)(?:\^(-?\d+))?", units):
        if name == "1":
            continue
        count = int(power or 1) * (-1 if sign == "/" else 1)
        if name not in definitions:
            raise Unknown(name)
        if definitions[name] is None:
            inner_factor, inner = Fraction(1), {name: 1}
        else:
            number, text = definitions[name]
            inner_factor, inner = measure(text)
            inner_factor *= number
        factor *= inner_factor ** count
        for base, n in inner.items():
            powers[base] = powers.get(base, 0) + n * count
    return factor, {base: n for base, n in powers.items() if n}


def rounded(number):
    value = int(number * 10000 + Fraction(1, 2))
    text = f"{value // 10000}.{value % 10000:04d}".rstrip("0").rstrip(".")
    return text


for words in questions:
    middle = words.index("to")
    try:
        parts = [(Fraction(n), *measure(u)) for n, u in zip(words[:middle:2], words[1:middle:2])]
        targets = [(u, *measure(u)) for u in words[middle + 1:]]
    except Unknown as unknown:
        print("unknown unit", unknown)
        continue
    kind = parts[0][2]
    if any(p[2] != kind for p in parts) or any(t[2] != kind for t in targets):
        print("cannot convert")
        continue
    amount = sum(n * factor for n, factor, _ in parts)
    answer = []
    for units, factor, _ in targets[:-1]:
        whole = amount // factor
        amount -= whole * factor
        answer.append(f"{whole} {units}")
    answer.append(f"{rounded(amount / targets[-1][1])} {targets[-1][0]}")
    print(" ".join(answer))
