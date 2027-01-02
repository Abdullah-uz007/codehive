import sys
steps, grid = int(sys.argv[1]), sys.stdin.read().split()
def after(g):
    def live(r, c):
        n = sum(g[y][x] == "#" for y in range(max(0, r - 1), min(len(g), r + 2))
                for x in range(max(0, c - 1), min(len(g[0]), c + 2)) if (y, x) != (r, c))
        return n == 3 or n == 2 and g[r][c] == "#"
    return ["".join("#" if live(r, c) else "." for c in range(len(g[0]))) for r in range(len(g))]
stable = None
for n in range(steps):
    new = after(grid)
    if new == grid:
        stable = n
        break
    grid = new
print("\n".join(grid))
if stable is not None:
    print("stable after", stable)
