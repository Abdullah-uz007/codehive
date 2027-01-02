import sys
text = sys.argv[1]
if not (text.isascii() and text.isdigit()):
    sys.exit("Invalid units")
units = int(text)
energy = min(units, 100) * 10 + max(0, min(units, 200) - 100) * 15 + max(0, units - 200) * 25
print(f"Energy: {energy:.2f}\nTax: {energy / 10:.2f}\nTotal: {energy * 1.1 + 50:.2f}")
