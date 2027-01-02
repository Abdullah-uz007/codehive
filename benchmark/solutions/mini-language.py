import re
import sys

TOKEN = re.compile(r'\s*("[^"]*"|\d+|[A-Za-z_]\w*|==|!=|<=|>=|[-+*/%<>=(),])')
LEVELS = [["or"], ["and"], ["==", "!=", "<", "<=", ">", ">="], ["+", "-"], ["*", "/", "%"]]
WORDS = {"let", "set", "print", "if", "else", "end", "while", "func", "return"}


class Problem(Exception):
    line = None


class Return(Exception):
    pass


def tokens_of(line):
    found, at = [], 0
    while line[at:].strip() and line[at:].strip()[0] != "#":
        match = TOKEN.match(line, at)
        found.append(match[1])
        at = match.end()
    return found


class Expression:
    def __init__(self, tokens):
        self.tokens, self.at = tokens, 0

    def peek(self):
        return self.tokens[self.at] if self.at < len(self.tokens) else None

    def take(self):
        self.at += 1
        return self.tokens[self.at - 1]

    def parse(self, level=0):
        if level == len(LEVELS):
            return self.unary()
        left = self.parse(level + 1)
        while self.peek() in LEVELS[level]:
            left = ("binary", self.take(), left, self.parse(level + 1))
        return left

    def unary(self):
        token = self.take()
        if token in ("-", "not"):
            return ("unary", token, self.unary())
        if token == "(":
            inner = self.parse()
            self.take()
            return inner
        if token[0] == '"':
            return ("value", token[1:-1])
        if token.isdigit():
            return ("value", int(token))
        if token in ("true", "false"):
            return ("value", token == "true")
        if self.peek() != "(":
            return ("name", token)
        self.take()
        arguments = []
        while self.peek() != ")":
            arguments.append(self.parse())
            if self.peek() == ",":
                self.take()
        self.take()
        return ("call", token, arguments)


def parse_block(ends):
    """Read statements up to one of these words. Returns them and the word that ended them."""
    global at
    block = []
    while at < len(lines):
        number, tokens = lines[at]
        at += 1
        word = tokens[0]
        if word in ends:
            return block, word
        rest = tokens[1:]
        if word in ("let", "set"):
            block.append((number, word, rest[0], Expression(rest[2:]).parse()))
        elif word in ("print", "return"):
            block.append((number, word, Expression(rest).parse()))
        elif word == "if":
            condition = Expression(rest).parse()
            yes, end = parse_block({"else", "end"})
            no = parse_block({"end"})[0] if end == "else" else []
            block.append((number, word, condition, yes, no))
        elif word == "while":
            block.append((number, word, Expression(rest).parse(), parse_block({"end"})[0]))
        elif word == "func":
            names = [t for t in rest[1:] if t not in ("(", ")", ",")]
            functions[rest[0]] = names, parse_block({"end"})[0]
        else:
            block.append((number, "call", Expression(tokens).parse()))
    return block, None


def is_number(value):
    return type(value) is int


def need_bool(value):
    if type(value) is not bool:
        raise Problem("type mismatch")
    return value


def evaluate(node, scope):
    kind = node[0]
    if kind == "value":
        return node[1]
    if kind == "name":
        for place in (scope, top):
            if node[1] in place:
                return place[node[1]]
        raise Problem(f"unknown name {node[1]}")
    if kind == "call":
        if node[1] not in functions:
            raise Problem(f"unknown name {node[1]}")
        values = [evaluate(x, scope) for x in node[2]]
        names, body = functions[node[1]]
        if len(names) != len(values):
            raise Problem("wrong number of arguments")
        try:
            run(body, dict(zip(names, values)))
        except Return as result:
            return result.args[0]
        return 0
    if kind == "unary":
        value = evaluate(node[2], scope)
        if node[1] == "not":
            return not need_bool(value)
        if not is_number(value):
            raise Problem("type mismatch")
        return -value
    _, sign, left, right = node
    a = evaluate(left, scope)
    if sign in ("and", "or"):
        if need_bool(a) == (sign == "or"):
            return a
        return need_bool(evaluate(right, scope))
    b = evaluate(right, scope)
    if sign in ("==", "!="):
        return (type(a) is type(b) and a == b) == (sign == "==")
    if sign == "+" and type(a) is type(b) is str:
        return a + b
    if not (is_number(a) and is_number(b)):
        raise Problem("type mismatch")
    if sign in ("/", "%"):
        if b == 0:
            raise Problem("division by zero")
        quotient = abs(a) // abs(b) * (1 if (a < 0) == (b < 0) else -1)
        return quotient if sign == "/" else a - b * quotient
    return {"+": a + b, "-": a - b, "*": a * b, "<": a < b, "<=": a <= b, ">": a > b,
            ">=": a >= b}[sign]


def run(block, scope):
    for statement in block:
        number, kind, *parts = statement
        try:
            if kind == "let":
                scope[parts[0]] = evaluate(parts[1], scope)
            elif kind == "set":
                value = evaluate(parts[1], scope)
                place = next((s for s in (scope, top) if parts[0] in s), None)
                if place is None:
                    raise Problem(f"unknown name {parts[0]}")
                place[parts[0]] = value
            elif kind == "print":
                value = evaluate(parts[0], scope)
                print(str(value).lower() if type(value) is bool else value)
            elif kind == "return":
                raise Return(evaluate(parts[0], scope))
            elif kind == "if":
                run(parts[1] if need_bool(evaluate(parts[0], scope)) else parts[2], scope)
            elif kind == "while":
                while need_bool(evaluate(parts[0], scope)):
                    run(parts[1], scope)
            else:
                evaluate(parts[0], scope)
        except Problem as problem:
            problem.line = problem.line or number
            raise


sys.setrecursionlimit(20000)
with open(sys.argv[1], encoding="utf-8") as f:
    lines = [(n, t) for n, t in enumerate(map(tokens_of, f.read().splitlines()), 1) if t]
at, functions, top = 0, {}, {}
program, _ = parse_block(set())
try:
    run(program, top)
except Problem as problem:
    print(f"error on line {problem.line}: {problem}")
    sys.exit(1)
