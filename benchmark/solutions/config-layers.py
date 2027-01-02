import re
import sys

file_name, shown, *arguments = sys.argv[1:]
settings, parents = {}, {}


def fail(message):
    print(f"error: {message}")
    sys.exit(1)


with open(file_name, encoding="utf-8") as f:
    current = None
    for line in f:
        line = line.strip()
        if not line or line[0] in ";#":
            continue
        if line.startswith("["):
            name, _, parent = line.strip("[]").partition(":")
            current = name.strip()
            settings.setdefault(current, [])
            if parent.strip():
                parents[current] = parent.strip()
        else:
            key, _, value = line.partition("=")
            settings[current].append((key.strip(), value.strip()))


def layers(section, extra=()):
    """Return the settings of a section, with the inherited ones, before references are replaced."""
    chain = []
    while section:
        if section in chain:
            fail(f"section loop at {section}")
        if section not in settings:
            fail(f"unknown section {section}")
        chain.append(section)
        section = parents.get(section)
    result = {}
    for name in reversed(chain):
        lines = settings[name] + (list(extra) if name == chain[0] else [])
        for key, value in lines:
            if value == "-":
                result.pop(key, None)
            else:
                result[key] = value
    return result


extra = [tuple(part.strip() for part in a.split("=", 1)) for a in arguments]
tables = {"": layers(shown, extra)}
active, done = [], {}


def final(where, key, written):
    """where is "" for the section to show with its arguments, or the name of a section."""
    if where not in tables:
        tables[where] = layers(where)
    if key not in tables[where]:
        fail(f"unknown key {written}")
    if (where, key) in active:
        fail(f"loop at {written}")
    if (where, key) not in done:
        active.append((where, key))

        def replace(match):
            if match.group() == "$$":
                return "$"
            section, _, name = match.group(1).rpartition(".")
            return final(section or where, name, match.group(1))

        done[where, key] = re.sub(r"\$\$|\$\{([^}]*)\}", replace, tables[where][key])
        active.pop()
    return done[where, key]


print("\n".join([f"{key} = {final('', key, key)}" for key in sorted(tables[""])]))
