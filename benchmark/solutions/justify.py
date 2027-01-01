import sys
width, lines = int(sys.argv[1]), [[]]
for word in sys.stdin.read().split():
    if lines[-1] and len(" ".join(lines[-1] + [word])) > width:
        lines.append([])
    lines[-1].append(word)
for i, words in enumerate(lines):
    gaps = len(words) - 1
    if i == len(lines) - 1 or gaps < 1:
        print(" ".join(words))
        continue
    each, extra = divmod(width - sum(map(len, words)), gaps)
    print("".join(w + " " * (each + (n < extra)) for n, w in enumerate(words[:-1])) + words[-1])
