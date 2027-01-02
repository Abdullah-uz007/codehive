import sys
value, source, target = float(sys.argv[1]), sys.argv[2].upper(), sys.argv[3].upper()
if source not in "CFK" or target not in "CFK":
    sys.exit(print("Unknown unit", file=sys.stderr) or 2)
kelvin = {"C": value + 273.15, "F": (value - 32) * 5 / 9 + 273.15, "K": value}[source]
if kelvin < -1e-9:
    sys.exit("Below absolute zero")
c = kelvin - 273.15
print(f"{ {'C': c, 'F': c * 9 / 5 + 32, 'K': kelvin}[target]:.2f} {target}")
