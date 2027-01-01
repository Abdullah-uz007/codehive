import sys
from string import ascii_lowercase as low, ascii_uppercase as up
n = int(sys.argv[2]) * (1 if sys.argv[1] == "encode" else -1) % 26
table = str.maketrans(low + up, low[n:] + low[:n] + up[n:] + up[:n])
sys.stdout.write(sys.stdin.read().translate(table))
