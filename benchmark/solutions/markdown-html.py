import html
import re
import sys


def safe(text):
    return html.escape(text, quote=False)


def partner(text, marker, at):
    """Find the closing marker, skipping escapes, code and, for a single *, double ones."""
    while at < len(text):
        if text[at] == "\\":
            at += 2
        elif text[at] == "`" and "`" in text[at + 1:]:
            at = text.index("`", at + 1) + 1
        elif text.startswith(marker, at):
            if marker == "*" and text.startswith("**", at):
                at += 2
                continue
            return at
        else:
            at += 1
    return -1


def inline(text):
    out, at = "", 0
    while at < len(text):
        c = text[at]
        if c == "\\" and text[at + 1:at + 2] in tuple("*`[\\"):
            out += safe(text[at + 1])
            at += 2
            continue
        if c == "`" and (end := text.find("`", at + 1)) > 0:
            out += f"<code>{safe(text[at + 1:end])}</code>"
            at = end + 1
            continue
        marker = "**" if text.startswith("**", at) else c
        if c == "*" and (end := partner(text, marker, at + len(marker))) > 0:
            tag = "strong" if marker == "**" else "em"
            out += f"<{tag}>{inline(text[at + len(marker):end])}</{tag}>"
            at = end + len(marker)
            continue
        if c == "[" and (end := partner(text, "]", at + 1)) > 0:
            url = re.compile(r"\]\(([^()\s]*)\)").match(text, end)
            if url:
                out += f'<a href="{safe(url[1])}">{inline(text[at + 1:end])}</a>'
                at = url.end()
                continue
        out += safe(c)
        at += 1
    return out


out, paragraph, lists = [], [], []  # lists: the open list tags, from the outside in


def end_paragraph():
    if paragraph:
        out.append(f"<p>{inline(' '.join(paragraph))}</p>")
        paragraph.clear()


def close_lists(depth):
    while len(lists) > depth:
        end_item()
        out.append(f"</{lists.pop()}>")


def end_item():
    # An item without a list inside it is closed on its own line.
    if out[-1].startswith("<li>") and not out[-1].endswith("</li>"):
        out[-1] += "</li>"
    else:
        out.append("</li>")


lines = iter(sys.stdin.read().splitlines())
for line in lines:
    item = re.fullmatch(r"( *)(-|\d+\.) (.*)", line)
    if item:
        end_paragraph()
        level, kind = len(item[1]) // 2 + 1, "ul" if item[2] == "-" else "ol"
        level = min(level, len(lists) + 1)
        close_lists(level)
        if len(lists) == level and lists[-1] != kind:
            close_lists(level - 1)
        if len(lists) == level:
            end_item()
        else:
            lists.append(kind)
            out.append(f"<{kind}>")
        out.append(f"<li>{inline(item[3].strip())}")
        continue
    close_lists(0)
    heading = re.fullmatch(r"(#{1,6}) (.*)", line)
    if line.strip() == "```":
        end_paragraph()
        code = []
        for inner in lines:
            if inner.strip() == "```":
                break
            code.append(inner)
        out.append(f"<pre><code>{safe(chr(10).join(code))}</code></pre>")
    elif heading:
        end_paragraph()
        size = len(heading[1])
        out.append(f"<h{size}>{inline(heading[2].strip())}</h{size}>")
    elif line.strip():
        paragraph.append(line.strip())
    else:
        end_paragraph()
end_paragraph()
close_lists(0)
print("\n".join(out))
