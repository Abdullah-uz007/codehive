import re
import sys
from itertools import groupby

matches = []
for number, line in enumerate(sys.stdin, 1):
    if not line.strip():
        continue
    found = re.fullmatch(r"\s*(\S+)\s+(\d+)-(\d+)\s+(\S+)\s*", line)
    if not found:
        sys.exit(f"Bad line {number}")
    matches.append((found[1], int(found[2]), int(found[3]), found[4]))


def totals(teams):
    """Played, points, goals for and against, from the matches between these teams."""
    table = {team: [0, 0, 0, 0] for team in teams}
    for home, scored, conceded, away in matches:
        if home in table and away in table:
            for team, plus, minus in ((home, scored, conceded), (away, conceded, scored)):
                row = table[team]
                row[0] += 1
                row[1] += 3 if plus > minus else plus == minus
                row[2] += plus
                row[3] += minus
    return table


def split(teams, key):
    ordered = sorted(teams, key=key, reverse=True)
    return [sorted(group) for _, group in groupby(ordered, key=key)]


def rank(teams):
    """Order teams with equal points. Returns groups, and a group shares its position."""
    if len(teams) == 1:
        return [teams]
    mini = totals(teams)
    groups = split(teams, lambda t: (mini[t][1], mini[t][2] - mini[t][3]))
    if len(groups) == 1:
        return split(teams, lambda t: (full[t][2] - full[t][3], full[t][2]))
    return [result for group in groups for result in rank(group)]


full = totals({team for match in matches for team in (match[0], match[3])})
position = 1
for same_points in split(full, lambda t: full[t][1]):
    for group in rank(same_points):
        for team in group:
            played, points, plus, minus = full[team]
            print(f"{position} {team} {played} {points} {plus}-{minus}")
        position += len(group)
