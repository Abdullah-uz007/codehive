import operator
import re
import sys

TOKEN = re.compile(r"\s*(\d+\.?\d*|\.\d+|[A-Za-z]\d+|[A-Za-z]+|<=|>=|<>|[-+*/(),:<>=])")
COMPARE = {"=": operator.eq, "<>": operator.ne, "<": operator.lt, "<=": operator.le,
           ">": operator.gt, ">=": operator.ge}


class CellError(Exception):
    pass


class Parser:
    """Turns a formula into a function without arguments that calculates it."""

    def __init__(self, text):
        self.tokens, at = [], 0
        text = text.rstrip()
        while at < len(text):
            found = TOKEN.match(text, at)
            if not found:
                raise CellError("#ERROR!")
            self.tokens.append(found[1].upper())
            at = found.end()
        self.at = 0

    def peek(self, ahead=0):
        at = self.at + ahead
        return self.tokens[at] if at < len(self.tokens) else None

    def take(self, wanted=None):
        token = self.peek()
        if token is None or wanted is not None and token != wanted:
            raise CellError("#ERROR!")
        self.at += 1
        return token

    def whole(self):
        answer = self.sum()
        if self.peek() is not None:
            raise CellError("#ERROR!")
        return answer

    def sum(self):
        left = self.product()
        while self.peek() in ("+", "-"):
            sign = 1 if self.take() == "+" else -1
            left = (lambda a, b, s: lambda: a() + s * b())(left, self.product(), sign)
        return left

    def product(self):
        left = self.unary()
        while self.peek() in ("*", "/"):
            if self.take() == "*":
                left = (lambda a, b: lambda: a() * b())(left, self.unary())
            else:
                left = (lambda a, b: lambda: divide(a(), b()))(left, self.unary())
        return left

    def unary(self):
        if self.peek() == "-":
            self.take()
            inner = self.unary()
            return lambda: -inner()
        token = self.take()
        if token == "(":
            inner = self.sum()
            self.take(")")
            return inner
        if re.match(r"[\d.]", token):
            return lambda: float(token)
        if re.fullmatch(r"[A-Z]\d+", token):
            return lambda: single(*position(token))
        if token == "IF":
            return self.condition()
        if token in ("SUM", "MIN", "MAX", "COUNT", "AVG"):
            return self.function(token)
        raise CellError("#ERROR!")

    def condition(self):
        self.take("(")
        a = self.sum()
        compare = COMPARE.get(self.take())
        if compare is None:
            raise CellError("#ERROR!")
        b = self.sum()
        self.take(",")
        yes = self.sum()
        self.take(",")
        no = self.sum()
        self.take(")")
        return lambda: yes() if compare(a(), b()) else no()

    def function(self, name):
        self.take("(")
        arguments = [self.argument()]
        while self.peek() == ",":
            self.take()
            arguments.append(self.argument())
        self.take(")")

        def calculate():
            numbers = [n for argument in arguments for n in argument()]
            if name == "SUM":
                return sum(numbers)
            if name == "COUNT":
                return len(numbers)
            if name == "AVG":
                return divide(sum(numbers), len(numbers))
            return (min if name == "MIN" else max)(numbers, default=0)

        return calculate

    def argument(self):
        if self.peek(1) == ":":
            first, _, last = self.take(), self.take(), self.take()
            if not all(re.fullmatch(r"[A-Z]\d+", x) for x in (first, last)):
                raise CellError("#ERROR!")
            (r1, c1), (r2, c2) = position(first), position(last)
            return lambda: [
                v for r in range(r1, r2 + 1) for c in range(c1, c2 + 1)
                if isinstance(v := value(r, c), (int, float))
            ]
        inner = self.sum()
        return lambda: [inner()]


def divide(a, b):
    if b == 0:
        raise CellError("#DIV/0!")
    return a / b


def position(name):
    return int(name[1:]) - 1, ord(name[0]) - ord("A")


def single(row, column):
    found = value(row, column)
    if isinstance(found, str):
        if found:
            raise CellError("#VALUE!")
        return 0
    return found


def value(row, column):
    """A number, a text, or "" for an empty cell. Raises CellError for a cell with an error."""
    if not (0 <= row < len(sheet) and 0 <= column < len(sheet[row])):
        return ""
    key = row, column
    if key not in known:
        known[key] = CellError("#CYCLE!")  # found again before it is ready: a cycle
        cell = sheet[row][column]
        try:
            if cell.startswith("="):
                known[key] = Parser(cell[1:]).whole()()
            else:
                known[key] = float(cell) if re.fullmatch(r"[+-]?(\d+\.?\d*|\.\d+)", cell) else cell
        except CellError as error:
            known[key] = error
    if isinstance(known[key], CellError):
        raise known[key]
    return known[key]


def show(row, column):
    try:
        found = value(row, column)
    except CellError as error:
        return str(error)
    if isinstance(found, str):
        return found
    text = f"{found:.4f}".rstrip("0").rstrip(".")
    return "0" if text == "-0" else text


sheet = [[cell.strip() for cell in line.split("|")] for line in sys.stdin.read().splitlines()]
known = {}
for r, cells in enumerate(sheet):
    print("|".join(show(r, c) for c in range(len(cells))))
