import csv
import sys
left, right = (list(csv.reader(open(p, newline="", encoding="utf-8"))) for p in sys.argv[1:3])
lk, rk = left[0].index(sys.argv[3]), right[0].index(sys.argv[3])
rest = [(row[rk], row[:rk] + row[rk + 1:]) for row in right]
out = csv.writer(sys.stdout, lineterminator="\n")
out.writerow(left[0] + rest[0][1])
for row in left[1:]:
    matches = [r for key, r in rest[1:] if key == row[lk]]
    for match in matches or [[""] * len(rest[0][1])]:
        out.writerow(row + match)
