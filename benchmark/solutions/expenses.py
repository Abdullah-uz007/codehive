import json
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path
path = Path("expenses.json")
totals = {k: Decimal(v) for k, v in json.loads(path.read_text()).items()} if path.exists() else {}
if sys.argv[1] == "add":
    try:
        amount = Decimal(sys.argv[2])
    except InvalidOperation:
        amount = Decimal(0)
    if not amount.is_finite() or amount <= 0:
        sys.exit("Invalid amount")
    name = sys.argv[3].lower()
    totals[name] = totals.get(name, Decimal(0)) + amount
    path.write_text(json.dumps({k: str(v) for k, v in totals.items()}))
    print("Saved")
else:
    for name, total in sorted(totals.items(), key=lambda x: (-x[1], x[0])):
        print(f"{name}: {total:.2f}")
    print(f"total: {sum(totals.values(), Decimal(0)):.2f}")
