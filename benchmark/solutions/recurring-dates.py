import sys
from calendar import monthrange
from datetime import date, timedelta

WEEKDAYS = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]
lines = [line.split() for line in sys.stdin.read().splitlines() if line.strip()]
first, last = map(date.fromisoformat, lines[0][1:])


def month_day(year, month, rule):
    days = monthrange(year, month)[1]
    if len(rule) == 1:
        return date(year, month, min(int(rule[0]), days))
    weekday = WEEKDAYS.index(rule[1])
    matching = [d for d in range(1, days + 1) if date(year, month, d).weekday() == weekday]
    if rule[0] == "last":
        return date(year, month, matching[-1])
    number = int(rule[0][0])
    return date(year, month, matching[number - 1]) if number <= len(matching) else None


def all_dates(every, unit, rule, start):
    """Every date of the event in order, until the end of the period to show."""
    if unit == "days":
        day = start
        while day <= last:
            yield day
            day += timedelta(days=every)
    elif unit == "weeks":
        monday = start - timedelta(days=start.weekday())
        wanted = sorted(WEEKDAYS.index(d) for d in rule[0].split(","))
        while monday <= last:
            yield from (monday + timedelta(days=d) for d in wanted)
            monday += timedelta(weeks=every)
    else:
        count = start.year * 12 + start.month - 1
        while date(count // 12, count % 12 + 1, 1) <= last:
            day = month_day(count // 12, count % 12 + 1, rule)
            if day:
                yield day
            count += every


found = []
for order, words in enumerate(lines[1:]):
    name, _, every, unit = words[:4]
    at = words.index("from", 4)
    rule = words[5:at]
    start = date.fromisoformat(words[at + 1])
    options = dict(zip(words[at + 2::2], words[at + 3::2]))
    dates = [d for d in all_dates(int(every), unit, rule, start) if d >= start]
    if "until" in options:
        dates = [d for d in dates if d <= date.fromisoformat(options["until"])]
    if "times" in options:
        dates = dates[: int(options["times"])]
    left_out = options.get("except", "").split(",")
    found += [(d, order, name) for d in dates if first <= d <= last and d.isoformat() not in left_out]

for day, _, name in sorted(found):
    print(day, name)
if not found:
    print("nothing")
