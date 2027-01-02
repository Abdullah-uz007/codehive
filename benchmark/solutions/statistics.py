import statistics as st
import sys
try:
    numbers = [float(x) for x in sys.stdin.read().split()]
    if not numbers:
        raise ValueError
except ValueError:
    sys.exit("Invalid input")
def show(name, value):
    print(f"{name}: " + f"{value:.3f}".rstrip("0").rstrip("."))
print("count:", len(numbers))
show("mean", st.mean(numbers))
show("median", st.median(numbers))
show("mode", min(st.multimode(numbers)))
show("stdev", st.stdev(numbers) if len(numbers) > 1 else 0)
