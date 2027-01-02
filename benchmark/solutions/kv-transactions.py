import re
import sys

now = 0
store = {}  # key -> (value, second at which it disappears, or None)
saved = []  # copies of the store, one for every open transaction


def there(key):
    return key in store and (store[key][1] is None or now < store[key][1])


for line in sys.stdin:
    command, *args = line.split()
    if command == "set":
        store[args[0]] = (args[1], now + int(args[2]) if len(args) > 2 else None)
    elif command == "add":
        value, end = store[args[0]] if there(args[0]) else ("0", None)
        if re.fullmatch(r"-?\d+", value):
            store[args[0]] = (str(int(value) + int(args[1])), end)
            print(store[args[0]][0])
        else:
            print("not a number")
    elif command in ("get", "ttl", "delete"):
        if not there(args[0]):
            print("nothing")
        elif command == "get":
            print(store[args[0]][0])
        elif command == "ttl":
            end = store[args[0]][1]
            print("forever" if end is None else end - now)
        else:
            del store[args[0]]
            print("deleted")
    elif command == "count":
        print(sum(there(key) and store[key][0] == args[0] for key in store))
    elif command == "keys":
        print(" ".join(sorted(filter(there, store))) or "nothing")
    elif command == "wait":
        now += int(args[0])
    elif command == "begin":
        saved.append(dict(store))
    elif not saved:
        print("no transaction")
    elif command == "commit":
        saved.pop()
    elif command == "rollback":
        store = saved.pop()
