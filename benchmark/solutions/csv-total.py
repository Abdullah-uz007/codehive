import csv
import sys
from decimal import Decimal
with open(sys.argv[1], newline="", encoding="utf-8") as f:
    reader = csv.DictReader(f)
    if sys.argv[2] not in (reader.fieldnames or []):
        sys.exit(f"No such column: {sys.argv[2]}")
    cells = [(row[sys.argv[2]] or "").strip() for row in reader]
print(f"{sum((Decimal(c.replace(',', '')) for c in cells if c), Decimal(0)):.2f}")
