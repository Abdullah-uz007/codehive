import sys
path, section, key = sys.argv[1:4]
sections, current = {}, None
for line in open(path, encoding="utf-8"):
    line = line.strip()
    if not line or line[0] in "#;":
        continue
    if line[0] == "[" and line[-1] == "]":
        current = sections.setdefault(line[1:-1].strip().lower(), {})
    elif current is not None and "=" in line:
        name, value = line.split("=", 1)
        current[name.strip().lower()] = value.strip()
if section.lower() not in sections:
    print("No section:", section, file=sys.stderr)
    sys.exit(2)
if key.lower() not in sections[section.lower()]:
    print("No key:", key, file=sys.stderr)
    sys.exit(3)
print(sections[section.lower()][key.lower()])
