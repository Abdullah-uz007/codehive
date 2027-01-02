import sys

orders = {"buy": [], "sell": []}  # lists of [ID, quantity, price], first in line first


def matches(side, price):
    """Orders on the other side that a new order can trade with, best first."""
    other = orders["sell" if side == "buy" else "buy"]
    sign = 1 if side == "buy" else -1
    good = [o for o in other if price is None or sign * o[2] <= sign * price]
    return sorted(good, key=lambda o: sign * o[2])


def place(side, name, quantity, price, whole):
    partners = matches(side, price)
    if whole and sum(o[1] for o in partners) < quantity:
        print(f"{name} dropped")
        return
    for partner in partners:
        if not quantity:
            break
        traded = min(quantity, partner[1])
        buyer, seller = (name, partner[0]) if side == "buy" else (partner[0], name)
        print(f"trade {buyer} {seller} {traded} {partner[2]}")
        quantity -= traded
        partner[1] -= traded
    for book in orders.values():
        book[:] = [o for o in book if o[1]]
    if quantity and price is not None:
        orders[side].append([name, quantity, price])


def find(name):
    for book in orders.values():
        for order in book:
            if order[0] == name:
                return book, order
    print(f"{name} not found")
    return None, None


for line in sys.stdin:
    command, *args = line.split()
    if command in orders:
        price = None if args[2] == "market" else int(args[2])
        place(command, args[0], int(args[1]), price, args[-1] == "all")
    elif command == "change":
        book, order = find(args[0])
        if order:
            if int(args[1]) > order[1]:
                book.remove(order)
                book.append(order)
            order[1] = int(args[1])
            print(f"{args[0]} changed")
    elif command == "cancel":
        book, order = find(args[0])
        if order:
            book.remove(order)
            print(f"{args[0]} cancelled {order[1]}")
    elif command == "book":
        for side in ("sell", "buy"):
            for price in sorted({o[2] for o in orders[side]}, reverse=True):
                print(side, price, sum(o[1] for o in orders[side] if o[2] == price))
        if not orders["sell"] and not orders["buy"]:
            print("empty")
