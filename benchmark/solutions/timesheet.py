import sys
from collections import defaultdict
from datetime import datetime, timedelta
from fractions import Fraction

rates, shifts = {}, defaultdict(list)
with open(sys.argv[1], encoding="utf-8") as f:
    for line in f:
        parts = line.split()
        if not parts:
            continue
        if parts[0] == "rate":
            rates[parts[1]] = int(parts[2])
        else:
            _, name, day, start, end, pause = parts
            begin = datetime.fromisoformat(f"{day} {start}")
            finish = datetime.fromisoformat(f"{day} {end}")
            if finish <= begin:
                finish += timedelta(days=1)
            shifts[name].append((begin, finish - timedelta(minutes=int(pause))))


def clock(minutes):
    return f"{minutes // 60}:{minutes % 60:02d}"


for name in sorted(shifts):
    week_minutes = defaultdict(int)
    paid = overtime = percent = 0
    for begin, finish in sorted(shifts[name]):
        week = begin.date() - timedelta(days=begin.weekday())
        moment, in_shift = begin, 0
        while moment < finish:
            extra = 100
            if moment.hour >= 22 or moment.hour < 6:
                extra += 25
            if moment.weekday() == 6:
                extra += 50
            if in_shift >= 480 or week_minutes[week] >= 2400:
                extra += 50
                overtime += 1
            percent += extra
            paid += 1
            in_shift += 1
            week_minutes[week] += 1
            moment += timedelta(minutes=1)
    pay = Fraction(rates[name] * percent, 6000)
    print(name, clock(paid), clock(overtime), int(pay + Fraction(1, 2)))
