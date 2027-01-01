import re
import sys
from collections import Counter
words = re.findall(r"[^\W\d_]+(?:'[^\W\d_]+)*", sys.stdin.read().lower())
counts = Counter(w for w in words if w not in {"a", "an", "and", "the", "of", "to", "in"})
for word, count in sorted(counts.items(), key=lambda x: (-x[1], x[0]))[:int(sys.argv[1])]:
    print(word, count)
