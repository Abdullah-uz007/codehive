import sys
from datetime import date, datetime, timedelta

length, first, last, people = 0, None, None, {}
busy = []


def clock(text):
    hours, minutes = text.split(":")
    return timedelta(hours=int(hours), minutes=int(minutes))


def span(text):
    start, end = text.split("-")
    return clock(start), clock(end)


for line in sys.stdin:
    words = line.split()
    if words[0] == "length":
        length = timedelta(minutes=int(words[1]))
    elif words[0] == "days":
        first, last = date.fromisoformat(words[1]), date.fromisoformat(words[2])
    elif words[0] == "person":
        offset = clock(words[2][1:]) * (-1 if words[2][0] == "-" else 1)
        people[words[1]] = (offset, *span(words[3]))
    elif words[0] == "busy":
        busy.append((words[1], datetime.fromisoformat(words[2]), *span(words[3])))

GAP = timedelta(minutes=10)


def possible(start):
    for offset, work_start, work_end in people.values():
        local = start + offset
        midnight = datetime(local.year, local.month, local.day)
        if midnight.weekday() > 4:
            return False
        if local < midnight + work_start or local + length > midnight + work_end:
            return False
    for name, midnight, busy_start, busy_end in busy:
        local = start + people[name][0]
        if local < midnight + busy_end + GAP and local + length > midnight + busy_start - GAP:
            return False
    return True


moment = datetime(first.year, first.month, first.day)
found = []
while moment.date() <= last and len(found) < 5:
    if possible(moment):
        found.append(moment.strftime("%Y-%m-%d %H:%M"))
    moment += timedelta(minutes=15)
print("\n".join(found) or "none")
