import sys

pattern, file_name = sys.argv[1:]
at_start = pattern.startswith("^")
pattern = pattern[1:] if at_start else pattern
at_end = pattern.endswith("$") and not pattern.endswith("\\$")
pattern = pattern[:-1] if at_end else pattern

DIGITS = set("0123456789")
LETTERS = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ")
CLASSES = {"d": DIGITS, "w": DIGITS | LETTERS | {"_"}, "s": {" ", "\t"}}
position = 0


def peek():
    return pattern[position] if position < len(pattern) else ""


def take():
    global position
    position += 1
    return pattern[position - 1]


# A parsed part is a function: (text, set of start positions) -> set of end positions.
def one_of(test):
    return lambda text, starts: {i + 1 for i in starts if i < len(text) and test(text[i])}


def alternatives():
    options = [sequence()]
    while peek() == "|":
        take()
        options.append(sequence())
    return lambda text, starts: set().union(*(option(text, starts) for option in options))


def sequence():
    parts = []
    while peek() not in ("", "|", ")"):
        parts.append(repeated(single()))

    def run(text, starts):
        for part in parts:
            starts = part(text, starts)
        return starts

    return run


def single():
    char = take()
    if char == "(":
        group = alternatives()
        take()
        return group
    if char == "[":
        negative = peek() == "^" and bool(take())
        chars = set()
        while peek() != "]":
            first = take()
            if peek() == "-" and pattern[position + 1] != "]":
                take()
                chars |= {chr(c) for c in range(ord(first), ord(take()) + 1)}
            else:
                chars.add(first)
        take()
        return one_of(lambda c: (c in chars) != negative)
    if char == ".":
        return one_of(lambda c: True)
    if char == "\\":
        char = take()
        if char in CLASSES:
            return one_of(lambda c: c in CLASSES[char])
    return one_of(lambda c: c == char)


def repeated(part):
    while peek() in ("*", "+", "?", "{"):
        sign = take()
        least, most = {"*": (0, None), "+": (1, None), "?": (0, 1)}.get(sign, (0, 0))
        if sign == "{":
            text = ""
            while peek() != "}":
                text += take()
            take()
            low, comma, high = text.partition(",")
            least = int(low)
            most = least if not comma else int(high) if high else None
        part = repeat(part, least, most)
    return part


def repeat(part, least, most):
    def run(text, starts):
        ends = set(starts) if least == 0 else set()
        seen, count = set(), 0
        while starts and (most is None or count < most):
            starts = part(text, starts)
            count += 1
            if count >= least:
                starts = starts - seen
                seen |= starts
                ends |= starts
        return ends

    return run


find = alternatives()
total = lines_found = 0
with open(file_name, encoding="utf-8") as f:
    for number, line in enumerate(f.read().splitlines(), 1):
        place, before = 0, total
        while place < len(line):
            ends = {e for e in find(line, {place}) if e > place and (not at_end or e == len(line))}
            if ends and (place == 0 or not at_start):
                print(f"{number}:{place + 1}:{line[place:max(ends)]}")
                total += 1
                place = max(ends)
            else:
                place += 1
        lines_found += total > before
print(f"{total} matches in {lines_found} lines")
