import json
import re
import sys
template = open(sys.argv[1], encoding="utf-8").read()
values, missing = json.load(open(sys.argv[2], encoding="utf-8")), {}
def fill(found):
    name, default = found[1].strip(), found[2]
    if name in values:
        value = values[name]
        return value if isinstance(value, str) else json.dumps(value)
    if default is None:
        missing[name] = True
        return ""
    return default
text = re.sub(r"\{\{([^{}|]+)(?:\|([^{}]*))?\}\}", fill, template)
if missing:
    sys.exit("\n".join(f"Missing: {name}" for name in missing))
sys.stdout.write(text)
