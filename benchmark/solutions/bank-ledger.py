import sys

accounts, holds, used_ids = {}, {}, set()
fees = 0


class Problem(Exception):
    pass


def account(name):
    if name not in accounts:
        raise Problem(f"unknown account {name}")
    return accounts[name]


def open_hold(hold_id):
    if hold_id not in holds:
        raise Problem(f"unknown hold {hold_id}")
    return holds[hold_id]


def available(name):
    held = sum(h["amount"] for h in holds.values() if h["name"] == name)
    return accounts[name]["balance"] + accounts[name]["limit"] - held


def need(name, amount):
    if amount > available(name):
        raise Problem("not enough money")


def run(command, args):
    global fees
    if command == "open":
        name, limit = args
        if name in accounts:
            raise Problem(f"account {name} exists")
        accounts[name] = {"balance": 0, "limit": int(limit)}
    elif command == "deposit":
        account(args[0])["balance"] += int(args[1])
    elif command == "withdraw":
        target = account(args[0])
        need(args[0], int(args[1]))
        target["balance"] -= int(args[1])
    elif command == "transfer":
        source, target, amount = args[0], args[1], int(args[2])
        payer, receiver = account(source), account(target)
        if source == target:
            raise Problem("same account")
        fee = (amount + 99) // 100
        need(source, amount + fee)
        payer["balance"] -= amount + fee
        receiver["balance"] += amount
        fees += fee
    elif command == "hold":
        name, hold_id, amount = args[0], args[1], int(args[2])
        account(name)
        if hold_id in used_ids:
            raise Problem(f"hold {hold_id} was used")
        need(name, amount)
        used_ids.add(hold_id)
        holds[hold_id] = {"name": name, "amount": amount}
    elif command == "capture":
        hold, amount = open_hold(args[0]), int(args[1])
        if amount > hold["amount"]:
            raise Problem("more than the hold")
        accounts[hold["name"]]["balance"] -= amount
        del holds[args[0]]
    elif command == "release":
        open_hold(args[0])
        del holds[args[0]]
    elif command == "show":
        print(args[0], account(args[0])["balance"], available(args[0]))


for number, line in enumerate(sys.stdin, 1):
    command, *args = line.split()
    try:
        run(command, args)
    except Problem as problem:
        print(f"line {number}: {problem}")
print(f"fees: {fees}")
