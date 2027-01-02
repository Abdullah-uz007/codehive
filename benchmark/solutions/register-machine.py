import sys

KINDS = {  # the kinds of arguments: register, value, operator, label
    "set": "rv", "add": "rv", "sub": "rv", "mul": "rv", "div": "rv", "mod": "rv", "in": "rl", "out": "v",
    "jump": "l", "if": "vovl", "push": "v", "pop": "r", "call": "l", "ret": "", "stop": "",
}
with open(sys.argv[1], encoding="utf-8") as f:
    lines = f.read().splitlines()
numbers = [int(n) for n in sys.argv[2:]]


def fail(line, message):
    print(f"error in line {line}: {message}")
    sys.exit(1)


program, labels, problems = [(0, [])], {}, []  # index 0 isn't used: instructions count from 1
for number, line in enumerate(lines, 1):
    words = line.split(";")[0].split()
    if words and words[0].endswith(":"):
        label = words.pop(0)[:-1]
        if label in labels:
            problems.append((number, 0, f"label {label} is defined twice"))
        labels[label] = len(program)
    if words:
        if words[0] not in KINDS:
            problems.append((number, 1, f"unknown instruction {words[0]}"))
        program.append((number, words))
for number, words in program[1:]:
    for kind, word in zip(KINDS.get(words[0], ""), words[1:]):
        if kind == "l" and word not in labels:
            problems.append((number, 2, f"unknown label {word}"))
if problems:
    number, _, message = min(problems)
    fail(number, message)


def wrap(number):
    return (number + 32768) % 65536 - 32768


registers, stack = dict.fromkeys("abcdefgh", 0), []


def value(word):
    return registers[word] if word in registers else int(word)


def pop(line):
    if not stack:
        fail(line, "stack is empty")
    return stack.pop()


at = 1
steps = 0
while at < len(program):
    if steps == 10000:
        print("stopped after 10000 steps")
        sys.exit(2)
    steps += 1
    line, (name, *args) = program[at]
    at += 1
    if name in ("set", "add", "sub", "mul", "div", "mod"):
        target, x = args[0], value(args[1])
        old = registers[target]
        if name in ("div", "mod") and x == 0:
            fail(line, "division by zero")
        registers[target] = wrap({
            "set": lambda: x, "add": lambda: old + x, "sub": lambda: old - x, "mul": lambda: old * x,
            "div": lambda: old // x, "mod": lambda: old % x,
        }[name]())
    elif name == "in":
        if numbers:
            registers[args[0]] = numbers.pop(0)
        else:
            at = labels[args[1]]
    elif name == "out":
        print(value(args[0]))
    elif name == "jump":
        at = labels[args[0]]
    elif name == "if":
        x, y = value(args[0]), value(args[2])
        if {"=": x == y, "!=": x != y, "<": x < y, ">": x > y}[args[1]]:
            at = labels[args[3]]
    elif name == "push":
        stack.append(value(args[0]))
    elif name == "pop":
        registers[args[0]] = pop(line)
    elif name == "call":
        stack.append(at)
        at = labels[args[0]]
    elif name == "ret":
        at = pop(line)
        if not 1 <= at < len(program):
            fail(line, f"no instruction {at}")
    elif name == "stop":
        break
