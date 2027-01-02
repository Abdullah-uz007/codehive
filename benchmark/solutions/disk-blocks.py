import sys
from itertools import groupby

lines = [line.split() for line in sys.stdin if line.strip()]
size = int(lines[0][1])
files = {}  # name -> list of parts, each a (first, last) pair


def owners():
    blocks = ["free"] * size
    for name, parts in files.items():
        for first, last in parts:
            blocks[first:last + 1] = [name] * (last - first + 1)
    return blocks


def pieces():
    """Return (owner, first, last) for every piece of the disk."""
    place, result = 0, []
    for owner, group in groupby(owners()):
        length = len(list(group))
        result.append((owner, place, place + length - 1))
        place += length
    return result


def written(first, last):
    return str(first) if first == last else f"{first}-{last}"


def show(name):
    print(f"{name}: {' '.join(written(*part) for part in files[name])}")


for command, *args in lines[1:]:
    name = args[0] if args else ""
    if command == "save":
        old, rest, parts = files.pop(name, None), int(args[1]), []
        areas = [(first, last) for owner, first, last in pieces() if owner == "free"]
        if sum(last - first + 1 for first, last in areas) < rest:
            if old:
                files[name] = old
            print(f"{name}: no space")
            continue
        while rest:
            fitting = [a for a in areas if a[1] - a[0] + 1 >= rest]
            if fitting:
                first, _ = min(fitting, key=lambda a: (a[1] - a[0], a[0]))
                parts.append((first, first + rest - 1))
                break
            area = min(areas, key=lambda a: (a[0] - a[1], a[0]))
            areas.remove(area)
            parts.append(area)
            rest -= area[1] - area[0] + 1
        files[name] = parts
        show(name)
    elif command in ("delete", "show"):
        if name not in files:
            print(f"{name}: not found")
        elif command == "show":
            show(name)
        else:
            del files[name]
            print(f"{name}: deleted")
    elif command == "compact":
        place = moved = 0
        for name in sorted(files, key=lambda n: min(files[n])):
            length = sum(last - first + 1 for first, last in files[name])
            moved += files[name] != [(place, place + length - 1)]
            files[name] = [(place, place + length - 1)]
            place += length
        print(f"{moved} files moved")
    elif command == "map":
        print(", ".join(f"{owner} {written(first, last)}" for owner, first, last in pieces()))
