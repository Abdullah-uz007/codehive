import sys
from datetime import date, timedelta
day, n = date.fromisoformat(sys.argv[1]), int(sys.argv[2])
off = set(open(sys.argv[3]).read().split()) if len(sys.argv) > 3 else set()
def works(d):
    return d.weekday() < 5 and d.isoformat() not in off
if n == 0 and not works(day):
    n = 1
while n:
    day += timedelta(1)
    n -= works(day)
print(day)
