import sys
from itertools import product

inputs, outputs, gates = [], [], {}
defined, twice, mentions, wrong = [], None, [], None


def stop(message):
    print(message)
    sys.exit(1)


def define(name):
    global twice
    if name in defined and twice is None:
        twice = name
    defined.append(name)


with open(sys.argv[1], encoding="utf-8") as f:
    for line in f:
        words = line.split("#")[0].split()
        if not words:
            continue
        if words[0] == "input" and words[1:2] != ["="]:
            inputs = words[1:]
            for name in inputs:
                define(name)
        elif words[0] == "output" and words[1:2] != ["="]:
            outputs = words[1:]
            mentions += outputs
        else:
            name, _, kind, *args = words
            define(name)
            if wrong is None and (len(args) != 1 if kind == "not" else len(args) < 2):
                wrong = name
            mentions += [a.lstrip("!") for a in args]
            gates.setdefault(name, (kind, args))

if twice:
    stop(f"{twice} is defined twice")
if wrong:
    stop(f"{wrong} has a wrong number of arguments")
for name in mentions:
    if name not in defined and name not in ("0", "1"):
        stop(f"{name} is not defined")


def needed_by(name):
    return [a.lstrip("!") for a in gates[name][1] if a.lstrip("!") in gates]


for name in sorted(gates):
    seen, todo = set(), needed_by(name)
    while todo:
        other = todo.pop()
        if other not in seen:
            seen.add(other)
            todo += needed_by(other)
    if name in seen:
        stop(f"{name} is part of a loop")


def value_of(arg, values):
    if arg.startswith("!"):
        return 1 - value_of(arg[1:], values)
    if arg in ("0", "1"):
        return int(arg)
    if arg not in values:
        kind, args = gates[arg]
        bits = [value_of(a, values) for a in args]
        values[arg] = {
            "and": lambda: min(bits), "nand": lambda: 1 - min(bits),
            "or": lambda: max(bits), "nor": lambda: 1 - max(bits),
            "xor": lambda: sum(bits) % 2, "not": lambda: 1 - bits[0],
        }[kind]()
    return values[arg]


print(*inputs, "|", *outputs)
for combination in product((0, 1), repeat=len(inputs)):
    values = dict(zip(inputs, combination))
    print(*combination, "|", *[value_of(name, values) for name in outputs])
