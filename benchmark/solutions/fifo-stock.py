import sys
from decimal import Decimal

stock = {}  # item -> list of single unit costs, oldest first
sales = {}  # item -> list of (price, unit costs)
lost = {}


def units(item):
    return stock.get(item, [])


def report():
    total_value = total_profit = Decimal(0)
    for item in sorted(stock):
        value = sum(stock[item], Decimal(0))
        profit = -lost.get(item, Decimal(0))
        for price, costs in sales.get(item, []):
            profit += price * len(costs) - sum(costs)
        total_value += value
        total_profit += profit
        print(f"{item}: {len(stock[item])} units, value {value:.2f}, profit {profit:.2f}")
    print(f"total: value {total_value:.2f}, profit {total_profit:.2f}")


for number, line in enumerate(sys.stdin, 1):
    command, *args = line.split()
    if command == "report":
        report()
        continue
    item, quantity = args[0], int(args[1])
    if command == "buy":
        stock.setdefault(item, []).extend([Decimal(args[2])] * quantity)
    elif command in ("sell", "lose"):
        if quantity > len(units(item)):
            print(f"line {number}: only {len(units(item))} {item} in stock")
            continue
        gone, stock[item] = stock[item][:quantity], stock[item][quantity:]
        if command == "sell":
            sales.setdefault(item, []).append((Decimal(args[2]), gone))
        else:
            lost[item] = lost.get(item, Decimal(0)) + sum(gone)
    elif command == "return":
        history = sales.get(item, [])
        if not history or quantity > len(history[-1][1]):
            print(f"line {number}: can't return {quantity} {item}")
            continue
        price, costs = history.pop()
        stock[item] = costs[-quantity:] + stock[item]
        if costs[:-quantity]:
            history.append((price, costs[:-quantity]))
