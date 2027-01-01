import json
import re
import sys
value = json.load(sys.stdin)
try:
    for name, index in re.findall(r"([^.\[\]]+)(?![^\[]*\])|\[(-?\d+)\]", sys.argv[1]):
        if name and not isinstance(value, dict) or index and not isinstance(value, list):
            raise KeyError
        value = value[name] if name else value[int(index)]
except (KeyError, IndexError):
    sys.exit("Not found")
print(value if isinstance(value, str) else json.dumps(value, separators=(",", ":"), ensure_ascii=False))
