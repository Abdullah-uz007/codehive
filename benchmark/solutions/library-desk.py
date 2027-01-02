import json
import os
import sys
from datetime import date, timedelta

FILE = "library.json"
data = {"copies": {}, "loans": [], "queues": {}, "owed": {}}
if os.path.exists(FILE):
    with open(FILE, encoding="utf-8") as f:
        data = json.load(f)


def fail(message):
    print(f"error: {message}")
    sys.exit(1)


def loan_of(member, book):
    for loan in data["loans"]:
        if loan["member"] == member and loan["book"] == book:
            return loan
    return None


def queue_of(book):
    return data["queues"].setdefault(book, [])


def in_library(book):
    return data["copies"][book] - sum(loan["book"] == book for loan in data["loans"])


def free_copies(book):
    return max(0, in_library(book) - len(queue_of(book)))


def add_days(day, days):
    return (date.fromisoformat(day) + timedelta(days=days)).isoformat()


command, *args = sys.argv[1:]
if command == "add":
    book, number = args
    data["copies"][book] = data["copies"].get(book, 0) + int(number)
    print(f"{book}: {data['copies'][book]} copies")
elif command == "borrow":
    member, book, day = args
    mine = [loan for loan in data["loans"] if loan["member"] == member]
    if book not in data["copies"]:
        fail("unknown book")
    if loan_of(member, book):
        fail("already borrowed")
    if any(loan["due"] < day for loan in mine):
        fail("late books")
    if data["owed"].get(member, 0) > 100:
        fail("owes money")
    if len(mine) >= 3:
        fail("limit")
    queue = queue_of(book)
    has_kept_copy = member in queue[: in_library(book)]
    if not has_kept_copy and not free_copies(book):
        fail("no copy")
    if member in queue:
        queue.remove(member)
    due = add_days(day, 14)
    data["loans"].append({"member": member, "book": book, "due": due, "renewed": False})
    print("due", due)
elif command == "return":
    member, book, day = args
    loan = loan_of(member, book)
    if not loan:
        fail("no such loan")
    data["loans"].remove(loan)
    late = (date.fromisoformat(day) - date.fromisoformat(loan["due"])).days
    if late > 0:
        fine = min(150, 10 * late)
        data["owed"][member] = data["owed"].get(member, 0) + fine
        print("fine", fine)
    else:
        print("ok")
elif command == "renew":
    member, book, day = args
    loan = loan_of(member, book)
    if not loan:
        fail("no such loan")
    if loan["due"] < day:
        fail("late")
    if loan["renewed"]:
        fail("renewed before")
    if len(queue_of(book)) > in_library(book):
        fail("reserved")
    loan.update(due=add_days(loan["due"], 14), renewed=True)
    print("due", loan["due"])
elif command == "reserve":
    member, book, day = args
    if book not in data["copies"]:
        fail("unknown book")
    if loan_of(member, book):
        fail("already borrowed")
    if member in queue_of(book):
        fail("already reserved")
    if free_copies(book):
        fail("copy free")
    queue_of(book).append(member)
    print("place", len(queue_of(book)))
elif command == "pay":
    member, amount = args[0], int(args[1])
    if amount > data["owed"].get(member, 0):
        fail("too much")
    data["owed"][member] = data["owed"].get(member, 0) - amount
    print("owes", data["owed"][member])
elif command == "status":
    member, day = args
    mine = [loan for loan in data["loans"] if loan["member"] == member]
    for loan in sorted(mine, key=lambda loan: (loan["due"], loan["book"])):
        print(f"{loan['book']} due {loan['due']}{' late' if loan['due'] < day else ''}")
    for book in sorted(data["queues"]):
        if member in data["queues"][book]:
            place = data["queues"][book].index(member) + 1
            print(f"{book} ready" if place <= in_library(book) else f"{book} place {place}")
    print("owes", data["owed"].get(member, 0))

with open(FILE, "w", encoding="utf-8") as f:
    json.dump(data, f)
