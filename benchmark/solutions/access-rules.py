import sys

parents, users, rules, checks = {}, {}, [], []
for number, line in enumerate(sys.stdin, 1):
    kind, rest = line.split(None, 1)
    if kind in ("role", "user"):
        name, others = rest.split(":")
        (parents if kind == "role" else users)[name.strip()] = others.split()
    elif kind == "check":
        checks.append(rest.split())
    else:
        owner, action, pattern = rest.split()
        rules.append((number, kind, owner, action, pattern))


def all_roles(user):
    found, todo = set(), list(users[user])
    while todo:
        role = todo.pop()
        if role not in found:
            found.add(role)
            todo += parents.get(role, [])
    return found


for user, action, path in checks:
    if user not in users:
        print(f"unknown user {user}")
        continue
    matching = [
        rule for rule in rules
        if rule[3] in ("*", action)
        and (path.startswith(rule[4][:-1]) if rule[4].endswith("*") else path == rule[4])
    ]
    own = [rule for rule in matching if rule[2] == user]
    if not own:
        roles = all_roles(user)
        own = [rule for rule in matching if rule[2] in roles]
    if not own:
        print("deny (no rule)")
        continue
    best = min(own, key=lambda r: (-len(r[4].rstrip("*")), r[3] == "*", r[1] != "deny", r[0]))
    print(f"{best[1]} (line {best[0]})")
