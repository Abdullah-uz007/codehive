import sys

lines = sys.stdin.read().splitlines()
stations = lines[0].split()
seat_count = int(lines[1])
booked = {}  # ID -> (start, end, seats)
waiting = []  # [ID, start, end, count]


def free_seats(start, end):
    return [
        seat for seat in range(1, seat_count + 1)
        if not any(seat in seats and s < end and start < e for s, e, seats in booked.values())
    ]


def try_booking(name, start, end, count):
    free = free_seats(start, end)
    if len(free) < count:
        return False
    booked[name] = (start, end, free[:count])
    print(f"{name}: seats {' '.join(map(str, free[:count]))}")
    return True


for line in lines[2:]:
    command, *args = line.split()
    if command == "book":
        name, first, last, count = args
        known = name in booked or any(w[0] == name for w in waiting)
        wrong_way = (
            first not in stations or last not in stations
            or stations.index(first) >= stations.index(last)
        )
        if known or wrong_way:
            print(f"{name}: error")
            continue
        wish = [name, stations.index(first), stations.index(last), int(count)]
        if not try_booking(*wish):
            waiting.append(wish)
            print(f"{name}: waiting")
    elif command == "cancel":
        name = args[0]
        if name in booked:
            del booked[name]
            print(f"{name}: cancelled")
            waiting[:] = [wish for wish in waiting if not try_booking(*wish)]
        elif any(w[0] == name for w in waiting):
            waiting[:] = [w for w in waiting if w[0] != name]
            print(f"{name}: cancelled")
        else:
            print(f"{name}: error")
    elif command == "seats":
        start, end = stations.index(args[0]), stations.index(args[1])
        print(f"{args[0]}-{args[1]} free: {len(free_seats(start, end))}")
