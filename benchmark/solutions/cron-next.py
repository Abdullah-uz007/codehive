import re
import sys
from datetime import datetime, timedelta

MONTHS = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()
DAYS = "SUN MON TUE WED THU FRI SAT".split()
LIMITS = [(0, 59, {}), (0, 23, {}), (1, 31, {}),
          (1, 12, {m: i for i, m in enumerate(MONTHS, 1)}), (0, 7, {d: i for i, d in enumerate(DAYS)})]


def field(text, low, high, names):
    def number(word):
        value = names[word] if word in names else int(word) if re.fullmatch(r"[0-9]+", word) else -1
        if not low <= value <= high:
            raise ValueError
        return value

    values = set()
    for part in text.upper().split(","):
        span, slash, step = part.partition("/")
        if slash and not (re.fullmatch(r"[0-9]+", step) and int(step) > 0):
            raise ValueError
        if span == "*":
            first, last = low, high
        elif "-" in span:
            first, last = map(number, span.split("-", 1))
            if first > last:
                raise ValueError
        else:
            first = last = number(span)
            if slash:
                raise ValueError
        values.update(range(first, last + 1, int(step or 1)))
    return values


fields = sys.argv[1].split()
try:
    if len(fields) != 5:
        raise ValueError
    minutes, hours, days, months, weekdays = (
        field(text, *limits) for text, limits in zip(fields, LIMITS)
    )
except ValueError:
    sys.exit("Invalid expression")
weekdays = {d % 7 for d in weekdays}
either = fields[2] != "*" and fields[4] != "*"
start, left = datetime.strptime(sys.argv[2], "%Y-%m-%d %H:%M"), int(sys.argv[3])
try:
    end = start.replace(year=start.year + 10)
except ValueError:
    end = start.replace(year=start.year + 10, day=28)


def matches():
    day = start.replace(hour=0, minute=0)
    while day <= end:
        good = [day.day in days, day.isoweekday() % 7 in weekdays]
        if day.month in months and (any(good) if either else all(good)):
            for hour in sorted(hours):
                for minute in sorted(minutes):
                    time = day.replace(hour=hour, minute=minute)
                    if start < time <= end:
                        yield time
        day += timedelta(1)


found = False
for time in matches():
    if left == 0:
        break
    found = True
    left -= 1
    print(time.strftime("%Y-%m-%d %H:%M"))
if not found:
    print("never")
