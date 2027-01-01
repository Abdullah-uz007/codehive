import re
import sys
text, units = sys.argv[1].strip(), [("d", 86400), ("h", 3600), ("m", 60), ("s", 1)]
found = re.fullmatch(r"\s*".join(rf"(?:(\d+){u})?" for u, _ in units), text)
if re.fullmatch(r"[0-9]+", text):
    left, parts = int(text), []
    for unit, size in units:
        if left >= size:
            parts.append(f"{left // size}{unit}")
            left %= size
    print(" ".join(parts) or "0s")
elif text and found:
    print(sum(int(n or 0) * size for n, (_, size) in zip(found.groups(), units)))
else:
    sys.exit("Invalid")
