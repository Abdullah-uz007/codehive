import re
import sys
for line in sys.stdin:
    if not line.strip():
        continue
    digits = re.sub(r"[\s-]", "", line)
    if not re.fullmatch(r"[0-9]{2,}", digits):
        print("bad input")
        continue
    total = sum(int(d) if i % 2 == 0 else sum(divmod(int(d) * 2, 10))
                for i, d in enumerate(reversed(digits)))
    print(digits, "invalid" if total % 10 else "valid")
