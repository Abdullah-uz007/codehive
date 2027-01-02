import sys
from fractions import Fraction


def rounded(amount):
    return int(amount + Fraction(1, 2))


stock, price, coupons, used, orders = {}, {}, {}, set(), {}
revenue = 0


def problem(oid, customer, wanted, code):
    if oid in orders:
        return "duplicate"
    for item in wanted:
        if item not in stock:
            return f"unknown item {item}"
    for item, qty in wanted.items():
        if qty > stock[item]:
            return f"not enough {item}"
    if code is not None:
        total = sum(qty * price[item] for item, qty in wanted.items())
        if code not in coupons or (customer, code) in used or total < coupons[code][1]:
            return "bad coupon"


for line in sys.stdin:
    command, *rest = line.split() or [""]
    if command == "stock":
        stock[rest[0]] = stock.get(rest[0], 0) + int(rest[1])
        price[rest[0]] = int(rest[2])
    elif command == "coupon":
        coupons[rest[0]] = int(rest[1]), int(rest[2])
    elif command == "order":
        oid, customer, items, code = (rest + [None])[:4]
        wanted = {}
        for part in items.split(","):
            item, qty = part.split(":")
            wanted[item] = wanted.get(item, 0) + int(qty)
        reason = problem(oid, customer, wanted, code)
        if reason:
            print(f"{oid} rejected: {reason}")
            continue
        keep = Fraction(100 - (coupons[code][0] if code else 0), 100)
        paid = {}
        for item, qty in wanted.items():
            stock[item] -= qty
            bulk = Fraction(95, 100) if qty >= 10 else 1
            paid[item] = [qty, price[item] * bulk * keep]  # units left to refund, paid per unit
        total = rounded(sum(qty * each for qty, each in paid.values()))
        total += 0 if total >= 5000 else 200
        orders[oid] = paid
        used.add((customer, code))
        revenue += total
        print(f"{oid} accepted: {total}")
    elif command == "refund":
        oid, item, qty = rest[0], rest[1], int(rest[2])
        entry = orders.get(oid, {}).get(item)
        if entry is None or qty > entry[0]:
            print(f"{oid} refund rejected")
            continue
        entry[0] -= qty
        stock[item] += qty
        amount = rounded(qty * entry[1])
        revenue -= amount
        print(f"{oid} refunded: {amount}")
    elif command == "report":
        print(f"revenue: {revenue}")
        for item in sorted(stock):
            print(f"{item}: {stock[item]}")
