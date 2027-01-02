import json
import sys
def walk(value, path):
    if isinstance(value, dict) and value:
        for key, item in value.items():
            walk(item, f"{path}.{key}" if path else key)
    elif isinstance(value, list) and value:
        for i, item in enumerate(value):
            walk(item, f"{path}[{i}]")
    else:
        print(path, "=", json.dumps(value, ensure_ascii=False))
walk(json.load(sys.stdin), "")
