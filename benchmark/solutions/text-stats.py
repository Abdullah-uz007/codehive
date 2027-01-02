import sys
text = sys.stdin.read()
words = text.split()
print("lines:", len(text.splitlines()))
print("words:", len(words))
print("longest:", max(words, key=len) if words else "-")
