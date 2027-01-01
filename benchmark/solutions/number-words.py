import re
import sys
ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
        "fifteen sixteen seventeen eighteen nineteen").split()
TENS = "- - twenty thirty forty fifty sixty seventy eighty ninety".split()
def words(n):
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10] + (f"-{ONES[n % 10]}" if n % 10 else "")
    size, name = (1000, "thousand") if n >= 1000 else (100, "hundred")
    return f"{words(n // size)} {name}" + (f" {words(n % size)}" if n % size else "")
text = sys.argv[1]
if not re.fullmatch(r"[+-]?[0-9]+", text) or abs(int(text)) > 999999:
    sys.exit("Out of range")
print(("minus " if int(text) < 0 else "") + words(abs(int(text))))
