import sys
accounts = {}
def apply(parts):
    if len(parts) != {"deposit": 3, "withdraw": 3, "transfer": 4}.get(parts[0] if parts else ""):
        return False
    if not (parts[-1].isascii() and parts[-1].isdigit() and int(parts[-1]) > 0):
        return False
    amount = int(parts[-1])
    if parts[0] != "deposit":
        if accounts.get(parts[1], 0) < amount:
            return False
        accounts[parts[1]] -= amount
    if parts[0] != "withdraw":
        target = parts[-2]
        accounts[target] = accounts.get(target, 0) + amount
    return True
for number, line in enumerate(sys.stdin, 1):
    if not apply(line.split()):
        print(f"line {number} rejected")
for name in sorted(accounts):
    print(name, accounts[name])
