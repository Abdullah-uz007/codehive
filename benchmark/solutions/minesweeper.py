import sys

lines = sys.stdin.read().splitlines()
width, height = map(int, lines[0].split())
mines = {
    (x, y) for y, row in enumerate(lines[1:height + 1], 1) for x, char in enumerate(row, 1) if char == "*"
}
opened, flags = set(), set()
state = ""


def neighbours(x, y):
    return [
        (a, b) for a in range(x - 1, x + 2) for b in range(y - 1, y + 2)
        if (a, b) != (x, y) and 1 <= a <= width and 1 <= b <= height
    ]


def number(square):
    return sum(n in mines for n in neighbours(*square))


def open_squares(squares):
    global state
    todo = [s for s in squares if s not in opened and s not in flags]
    while todo:
        square = todo.pop()
        if square in opened:
            continue
        opened.add(square)
        if square not in mines and number(square) == 0:
            todo += [n for n in neighbours(*square) if n not in opened and n not in flags]
    if opened & mines:
        state = "lost"
    elif len(opened) == width * height - len(mines):
        state = "won"
    if state:
        print(state)


def shown(square):
    if square in flags:
        return "X" if state == "lost" and square not in mines else "F"
    if square in opened:
        return "*" if square in mines else str(number(square) or ".")
    return "+" if state == "lost" and square in mines else "#"


for line in lines[height + 1:]:
    command, *place = line.split()
    if command == "show":
        for y in range(1, height + 1):
            print("".join(shown((x, y)) for x in range(1, width + 1)))
        continue
    if state:
        continue
    square = tuple(map(int, place))
    if command == "open" and square not in opened and square not in flags:
        if not opened and square in mines:
            free = next(
                (x, y) for y in range(1, height + 1) for x in range(1, width + 1) if (x, y) not in mines
            )
            mines.add(free)
            mines.remove(square)
        open_squares([square])
    elif command == "flag" and square not in opened:
        flags ^= {square}
    elif command == "chord" and square in opened:
        around = neighbours(*square)
        if sum(n in flags for n in around) == number(square):
            open_squares(around)
