import sys
b = "".join(sys.stdin.read().split())
lines = [b[0:3], b[3:6], b[6:9], b[0::3], b[1::3], b[2::3], b[0::4], b[2:7:2]]
x, o, xw, ow = b.count("X"), b.count("O"), "XXX" in lines, "OOO" in lines
if x - o not in (0, 1) or xw and ow or xw and x == o or ow and x > o:
    print("impossible")
elif xw or ow:
    print("X wins" if xw else "O wins")
elif "." not in b:
    print("draw")
else:
    print("X to move" if x == o else "O to move")
