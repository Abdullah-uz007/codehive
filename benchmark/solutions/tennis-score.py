import sys

names, *lines = [line.split() for line in sys.stdin if line.strip()]
sets = []  # finished sets as text
won = [0, 0]  # sets
games, points = [0, 0], [0, 0]
turn = 0  # the player who serves this game or starts this tie-break
had, used = [0, 0], [0, 0]  # break points


def tie_break():
    """Return the points that are needed, or 0 in a normal game."""
    if won == [1, 1]:
        return 10
    return 7 if games == [6, 6] else 0


def server():
    if tie_break():
        return (turn + (sum(points) + 1) // 2) % 2
    return turn


def play(player):
    global games, points, turn
    needed = tie_break()
    receiver = 1 - server()
    if not needed and points[receiver] >= 3 and points[receiver] > points[1 - receiver]:
        had[receiver] += 1
        used[receiver] += player == receiver
    points[player] += 1
    if points[player] < (needed or 4) or points[player] - points[1 - player] < 2:
        return
    turn = 1 - turn
    lost = points[1 - player]
    if needed == 10:
        sets.append(f"{points[0]}-{points[1]}")
        won[player] += 1
        return
    points = [0, 0]
    games[player] += 1
    if needed or (games[player] >= 6 and games[player] - games[1 - player] >= 2):
        sets.append(f"{games[0]}-{games[1]}" + (f"({lost})" if needed else ""))
        won[player] += 1
        games = [0, 0]


def score():
    parts = [" ".join(sets)] if sets else []
    if 2 in won:
        return " | ".join([*parts, f"{names[won.index(2)]} wins"])
    if won != [1, 1]:
        parts.append(f"{games[0]}-{games[1]}")
    if tie_break():
        parts.append(f"{points[0]}-{points[1]}")
    elif min(points) < 3:
        parts.append("-".join(("0", "15", "30", "40")[p] for p in points))
    elif points[0] == points[1]:
        parts.append("deuce")
    else:
        parts.append(f"advantage {names[points[1] > points[0]]}")
    return " | ".join([*parts, f"{names[server()]} serves"])


for line in lines:
    for letter in "".join(line):
        if 2 not in won:
            play("AB".index(letter))
    print(score())
for player in (0, 1):
    print(f"{names[player]}: {used[player]} of {had[player]} break points")
