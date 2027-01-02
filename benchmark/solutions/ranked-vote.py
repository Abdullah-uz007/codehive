import sys

first, *lines = [line.strip() for line in sys.stdin if line.strip()]
candidates = [name.strip() for name in first.split(":", 1)[1].split(",")]

ballots = []  # (number of voters, ranking)
for line in lines:
    number, _, text = line.partition(":")
    seen, ranking = set(), []
    for place in text.split(">"):
        names = []
        for name in (part.strip() for part in place.split("=")):
            if name in candidates and name not in seen:
                names.append(name)
                seen.add(name)
        if len(names) > 1:
            break
        ranking += names
    ballots.append((int(number), ranking))

race = list(candidates)
rounds = []
while True:
    votes, exhausted = dict.fromkeys(race, 0), 0
    for number, ranking in ballots:
        choice = next((name for name in ranking if name in race), None)
        if choice is None:
            exhausted += number
        else:
            votes[choice] += number
    rounds.append(votes)
    order = sorted(race, key=lambda name: -votes[name])
    print(f"Round {len(rounds)}: " + "".join(f"{n} {votes[n]}, " for n in order) + f"exhausted {exhausted}")
    total = sum(votes.values())
    if total == 0:
        print("no winner")
        break
    if votes[order[0]] * 2 > total:
        print(f"{order[0]} wins")
        break
    loser = min(race, key=lambda n: ([r[n] for r in reversed(rounds)], -candidates.index(n)))
    print(f"{loser} drops out")
    race.remove(loser)
