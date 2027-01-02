import sys

text, cursor, anchor = "", 0, 0  # the text between anchor and cursor is selected
remembered = ""
undo_list, redo_list = [], []  # changes as (state before, state after)
typing = False


def limit(place):
    return max(0, min(len(text), place))


def replace(start, end, new, together=False):
    """Put new text in the place of text[start:end] and remember the change."""
    global text, cursor, anchor
    before = (text, cursor, anchor)
    text = text[:start] + new + text[end:]
    cursor = anchor = start + len(new)
    if together:
        before = undo_list.pop()[0]
    undo_list.append((before, (text, cursor, anchor)))
    redo_list.clear()


for line in sys.stdin:
    command, _, rest = line.rstrip("\r\n").partition(" ")
    start, end = min(cursor, anchor), max(cursor, anchor)
    if command == "show":
        marks = [(cursor, "|")] if start == end else [
            (start, "[|" if cursor == start else "["), (end, "|]" if cursor == end else "]")
        ]
        shown, last = "", 0
        for place, mark in marks:
            shown += text[last:place] + mark
            last = place
        print(shown + text[last:])
        continue
    if command == "type":
        replace(start, end, rest, together=typing)
    elif command in ("left", "right"):
        steps = int(rest)
        if start != end and steps:
            cursor = start if command == "left" else end
            steps -= 1
        cursor = anchor = limit(cursor + (steps if command == "right" else -steps))
    elif command in ("home", "end"):
        cursor = anchor = 0 if command == "home" else len(text)
    elif command == "select":
        cursor = limit(cursor + int(rest))
    elif command == "back":
        if start == end:
            start = limit(cursor - int(rest))
        if start != end:
            replace(start, end, "")
    elif command in ("copy", "cut") and start != end:
        remembered = text[start:end]
        if command == "cut":
            replace(start, end, "")
    elif command == "paste" and remembered:
        replace(start, end, remembered)
    elif command == "undo" and undo_list:
        redo_list.append(undo_list.pop())
        text, cursor, anchor = redo_list[-1][0]
    elif command == "redo" and redo_list:
        undo_list.append(redo_list.pop())
        text, cursor, anchor = undo_list[-1][1]
    typing = command == "type"
