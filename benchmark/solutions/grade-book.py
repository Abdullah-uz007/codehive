import sys
from collections import defaultdict
from fractions import Fraction

categories, scores, bonus, students = {}, defaultdict(list), defaultdict(int), set()
with open(sys.argv[1], encoding="utf-8") as f:
    for line in f:
        words = line.split()
        if not words:
            continue
        if words[0] == "category":
            categories[words[1]] = (int(words[2]), int(words[3]))
            continue
        students.add(words[1])
        if words[0] == "bonus":
            bonus[words[1]] += Fraction(words[2])
        elif words[3] != "excused":
            points, most = words[3].split("/")
            days = int(words[5]) if len(words) > 4 else 0
            percent = 100 * Fraction(points) / Fraction(most) * (1 - Fraction(min(days, 5), 10))
            scores[words[1], words[2]].append(percent)


def final(student):
    """Return the final percentage in tenths, or None."""
    total = weights = Fraction(0)
    for name, (weight, drop) in categories.items():
        values = sorted(scores[student, name], reverse=True)
        if values:
            counting = values[: max(1, len(values) - drop)]
            total += weight * sum(counting) / len(counting)
            weights += weight
    if not weights:
        return None
    percent = min(Fraction(100), total / weights + bonus[student])
    return int(percent * 10 + Fraction(1, 2))


results = {student: final(student) for student in students}
graded = sorted((s for s in students if results[s] is not None), key=lambda s: (-results[s], s))
for student in graded:
    tenths = results[student]
    place = 1 + sum(results[other] > tenths for other in graded)
    grade = next((g for g, least in (("A", 900), ("B", 800), ("C", 700), ("D", 600)) if tenths >= least), "F")
    print(f"{place} {student} {tenths // 10}.{tenths % 10} {grade}")
for student in sorted(s for s in students if results[s] is None):
    print(f"- {student} - -")
