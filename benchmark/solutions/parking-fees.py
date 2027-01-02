import sys
from datetime import datetime, timedelta


def full_fee(start, end):
    minutes = int((end - start).total_seconds() // 60)
    if minutes <= 15:
        return 0
    fee = period = 0
    for n in range((minutes + 59) // 60):
        if n % 24 == 0:
            fee, period = fee + min(period, 900), 0
        hour = start + timedelta(hours=n)
        price = 100 if 8 <= hour.hour < 20 else 40
        period += price // 2 if hour.weekday() == 6 else price
    return fee + min(period, 900)


stays = []
with open(sys.argv[1], encoding="utf-8") as f:
    for line in f:
        if line.strip():
            plate, start, end = line.split()
            stays.append((plate, datetime.fromisoformat(start), datetime.fromisoformat(end)))

fees, paid = {}, {}
for n, (plate, start, end) in sorted(enumerate(stays), key=lambda x: x[1][1]):
    if end < start:
        continue
    fee = full_fee(start, end)
    if fee:
        month = plate, start.year, start.month
        paid[month] = paid.get(month, 0) + 1
        if paid[month] > 2:
            fee = fee * 8 // 10
    fees[n] = fee

totals = {}
for n, (plate, _, _) in enumerate(stays):
    print(plate, fees.get(n, "error"))
    if n in fees:
        totals[plate] = totals.get(plate, 0) + fees[n]
for plate in sorted(totals):
    print("total", plate, totals[plate])
