import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

folder = Path(sys.argv[1])
days, weeks, months = map(int, sys.argv[2:])
if not folder.is_dir():
    print(f"error: no folder {sys.argv[1]}")
    sys.exit(1)

groups = {}  # name -> list of (time, file)
for path in folder.iterdir():
    match = re.fullmatch(r"(.+)-([0-9]{4}-[0-9]{2}-[0-9]{2})(?:-([0-9]{4}))?\.zip", path.name)
    if not match or not path.is_file():
        continue
    try:
        time = datetime.strptime(match[2] + (match[3] or "0000"), "%Y-%m-%d%H%M")
    except ValueError:
        continue
    groups.setdefault(match[1], []).append((time, path))

rules = [
    ("daily", days, lambda t: t.date()),
    ("weekly", weeks, lambda t: t.date() - timedelta(days=t.weekday())),
    ("monthly", months, lambda t: (t.year, t.month)),
]
for name in sorted(groups):
    backups = sorted(groups[name], reverse=True)
    reasons = {path: [] for _, path in backups}
    reasons[backups[0][1]].append("newest")
    for reason, count, period in rules:
        seen = []
        for time, path in backups:
            if period(time) not in seen and len(seen) < count:
                seen.append(period(time))
                reasons[path].append(reason)
    for _, path in backups:
        if reasons[path]:
            print(f"{path.name}: keep {' '.join(reasons[path])}")
        else:
            path.unlink()
            print(f"{path.name}: delete")
if not groups:
    print("no backups")
