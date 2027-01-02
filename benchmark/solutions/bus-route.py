import sys

buses, changes, questions = {}, {}, []
for line in sys.stdin:
    kind, _, rest = line.strip().partition(" ")
    if kind == "bus":
        name, stops = rest.split(":", 1)
        buses[name.strip()] = [tuple(stop.strip().rsplit(" ", 1)) for stop in stops.split(",")]
    elif kind == "change":
        stop, minutes = rest.rsplit(" ", 1)
        changes[stop.strip()] = int(minutes)
    elif kind == "from":
        start, rest = rest.split(" to ")
        goal, time = rest.split(" after ")
        questions.append((start.strip(), goal.strip(), time.strip()))


def minutes(text):
    return int(text[:2]) * 60 + int(text[3:])


def connections(stop, earliest, goal, used=(), left=None):
    """Yield (arrival, number of buses, -departure, names) for every way to get to the goal."""
    for name, stops in buses.items():
        if name in used:
            continue
        for i, (here, time) in enumerate(stops):
            if here != stop or minutes(time) < earliest:
                continue
            start = minutes(time) if left is None else left
            for there, arrival in stops[i + 1:]:
                if there == goal:
                    yield minutes(arrival), len(used) + 1, -start, (*used, name)
                else:
                    ready = minutes(arrival) + changes.get(there, 5)
                    yield from connections(there, ready, goal, (*used, name), start)


def clock(time):
    return f"{time // 60:02d}:{time % 60:02d}"


for start, goal, time in questions:
    best = min(connections(start, minutes(time), goal), default=None)
    if best:
        arrival, _, departure, names = best
        print(f"{clock(-departure)}-{clock(arrival)} {', '.join(names)}")
    else:
        print("no connection")
