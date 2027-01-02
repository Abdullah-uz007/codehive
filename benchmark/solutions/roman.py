import sys
PAIRS = [(1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"), (50, "L"),
         (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]
def roman(n):
    out = ""
    for value, text in PAIRS:
        out += text * (n // value)
        n %= value
    return out
value = sys.argv[1]
table = {roman(n): n for n in range(1, 4000)}
if value.isascii() and value.isdigit() and 1 <= int(value) <= 3999:
    print(roman(int(value)))
elif value.upper() in table:
    print(table[value.upper()])
else:
    sys.exit("Invalid")
