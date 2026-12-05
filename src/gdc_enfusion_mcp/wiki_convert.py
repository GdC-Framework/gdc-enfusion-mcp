"""Convert a MediaWiki XML export of the BI wiki (Arma Reforger namespace) into pages.json.

Usage:
    gdc-enfusion-mcp-wiki-convert <export.xml> [<pages.json>]   (or python -m gdc_enfusion_mcp.wiki_convert)

pages.json defaults to <ENFUSION_DATA_DIR>/wiki/pages.json. Pages of other sources
already in pages.json (the engine docs) are kept; "bistudio-wiki" pages are replaced.
The previous pages.json is backed up first.

The output text is Markdown-like: "## Heading", "- item", "1. item", Markdown tables,
fenced code blocks. Code is protected during the conversion (generic types such as
array<string> are kept), and the wiki templates are expanded by meaning
({{Controls|Ctrl|O}} -> Ctrl+O, {{GVI|armaR|1.6.0}} -> (since 1.6.0), ...).
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from pathlib import Path
from xml.etree import ElementTree

BASE_URL = "https://community.bistudio.com/wiki"
NAMESPACE_PREFIX = "Arma Reforger:"
SKIP_TITLES = {"Doxygen", "OFPEC Tags List", "Steam"}
MIN_LENGTH = 50

GAME_NAMES = {"armaR": "Arma Reforger", "arma3": "Arma 3", "arma4": "Arma 4", "arma": "Arma",
              "dayz": "DayZ", "enfusion": "Enfusion", "tkoh": "Take On Helicopters"}
DROPPED = {"GameCategory", "TOC", "Clear", "Youtube", "Gallery", "Stub", "Cleanup"}
ICONS = {"checked": "✔", "unchecked": "✘", "cross": "✘", "unknown": "?"}

PIPE = "\x02"  # {{!}}: a literal | that must not split table cells
CODE = "\x01"  # placeholder delimiter for protected code


# ── Generic helpers ──────────────────────────────────────────────────────────

def _split_top(text: str, sep: str = "|") -> list[str]:
    """Split on `sep` outside {{ }} and [[ ]]."""
    parts, depth, cur, i = [], 0, [], 0
    while i < len(text):
        two = text[i:i + 2]
        if two in ("{{", "[["):
            depth += 1
            cur.append(two)
            i += 2
            continue
        if two in ("}}", "]]") and depth:
            depth -= 1
            cur.append(two)
            i += 2
            continue
        if depth == 0 and text.startswith(sep, i):
            parts.append("".join(cur))
            cur = []
            i += len(sep)
            continue
        cur.append(text[i])
        i += 1
    parts.append("".join(cur))
    return parts


def _find_close(text: str, start: int, open_: str, close: str) -> int:
    """Index of the `close` matching the `open_` at `start`, or -1."""
    depth, i = 0, start
    while i < len(text):
        if text.startswith(open_, i):
            depth += 1
            i += len(open_)
        elif text.startswith(close, i):
            depth -= 1
            if depth == 0:
                return i
            i += len(close)
        else:
            i += 1
    return -1


def _short_title(target: str) -> str:
    t = target.strip().replace("_", " ")
    t = t[len(NAMESPACE_PREFIX):] if t.startswith(NAMESPACE_PREFIX) else t
    return t.split("#", 1)[0].strip() or t.strip()


# ── Code protection ──────────────────────────────────────────────────────────

class _Codes:
    def __init__(self) -> None:
        self.items: list[str] = []

    def add(self, rendered: str) -> str:
        self.items.append(rendered)
        return f"{CODE}{len(self.items) - 1}{CODE}"

    def restore(self, text: str) -> str:
        return re.sub(CODE + r"(\d+)" + CODE, lambda m: self.items[int(m.group(1))], text)


def _block(lang: str, code: str) -> str:
    return f"\n```{lang}\n{code.strip(chr(10))}\n```\n"


def _protect_code(text: str, codes: _Codes) -> str:
    def enforce(m):
        attrs, code = m.group(1) or "", m.group(2)
        if "inline" in attrs:
            return codes.add(f"`{code.strip()}`")
        return codes.add(_block("enforce", code))

    def highlight(m):
        attrs, code = m.group(1) or "", m.group(2)
        lang = re.search(r'lang\s*=\s*"?([\w#+-]+)', attrs)
        if "inline" in attrs:
            return codes.add(f"`{code.strip()}`")
        return codes.add(_block(lang.group(1) if lang else "", code))

    text = re.sub(r"<enforce(\s[^>]*)?>(.*?)</enforce>", enforce, text, flags=re.S | re.I)
    text = re.sub(r"<(?:syntaxhighlight|source)(\s[^>]*)?>(.*?)</(?:syntaxhighlight|source)>", highlight, text, flags=re.S | re.I)
    text = re.sub(r"<sqf(\s[^>]*)?>(.*?)</sqf>", lambda m: codes.add(_block("sqf", m.group(2))), text, flags=re.S | re.I)
    text = re.sub(r"<pre[^>]*>(.*?)</pre>", lambda m: codes.add(_block("", m.group(1))), text, flags=re.S | re.I)
    text = re.sub(r"<nowiki>(.*?)</nowiki>", lambda m: codes.add(m.group(1)), text, flags=re.S | re.I)
    text = re.sub(r"<code>(.*?)</code>", lambda m: codes.add(f"`{m.group(1)}`"), text, flags=re.S | re.I)
    return text


# ── Templates ────────────────────────────────────────────────────────────────

def _template(name: str, args: list[str]) -> str:
    """Expansion of one template; args are already converted."""
    pos = [a for a in args if not re.match(r"^\s*\w+\s*=", a)]
    named = dict((k.strip(), v.strip()) for k, v in (a.split("=", 1) for a in args if re.match(r"^\s*\w+\s*=", a)))
    a = [x.strip() for x in pos]
    n = name.strip()
    key = n.lower()
    if n in GAME_NAMES:
        return GAME_NAMES[n]
    if n in DROPPED or key.startswith("displaytitle"):
        return ""
    if n == "!":
        return PIPE
    if n == "=":
        return "="
    if key == "hl":
        return f"`{a[0]}`" if a else ""
    if key == "link":
        if not a:
            return ""
        target, label = a[0], (a[1] if len(a) > 1 else "")
        if target.startswith(("http", "enfusion://")):
            return f"{label} ({target})" if label else target
        return label or _short_title(target)
    if n == "Link/Enfusion":
        # {{Link/Enfusion|armaR|Class|member...}}
        return ".".join(x for x in a[1:3] if x) or ""
    if key == "controls":
        return "+".join(a)
    if key == "icon":
        return ICONS.get(a[0].lower(), f"[{a[0]}]") if a else ""
    if key == "gvi":
        return f"(since {a[1]})" if len(a) > 1 else ""
    if key in ("feature", "informative", "important", "warning"):
        kind = a[0] if key == "feature" and len(a) > 1 else key
        body = a[-1] if a else ""
        # No "> " prefix on each line: the body may hold a table or a list.
        # Wiki bold, converted after the lists (a leading ** would be read as a list).
        return f"\n\n'''{kind.capitalize()}:''' {body}\n\n"
    if key in ("messagebox", "hatnote", "sticky"):
        return "\n" + (a[0] if a else "") + "\n"
    if key == "argtitle":
        level = int(a[0]) if a and a[0].isdigit() else 2
        title = " ".join(x for x in a[1:] if x)
        return "\n" + "=" * level + f" {title} " + "=" * level + "\n"
    if key == "n/a":
        return "n/a"
    if key == "name":
        return {"bi": "Bohemia Interactive"}.get(a[0], a[0]) if a else ""
    if key == "color":
        return a[1] if len(a) > 1 else ""
    if key == "colorball":
        return f"[{a[0]}]" if a else ""
    if key == "wiki":
        return f"[{' '.join(x for x in a if x)}]"
    if key == "sic":
        return f"{a[0]} [sic]" if a else ""
    if key == "columns":
        return a[-1] if a else ""
    if n.startswith("Infobox/"):
        return "\n" + "\n".join(f"- {k}: {v}" for k, v in named.items() if v) + "\n"
    # Unknown template: keep its text content, drop its name.
    return " ".join(x for x in a if x)


def _expand_templates(text: str) -> str:
    out, i = [], 0
    while True:
        j = text.find("{{", i)
        if j < 0:
            out.append(text[i:])
            return "".join(out)
        if text.startswith("{{{", j):  # template parameter, not a call
            out.append(text[i:j + 3])
            i = j + 3
            continue
        k = _find_close(text, j, "{{", "}}")
        out.append(text[i:j])
        if k < 0:
            # Unclosed template (an error in the wiki source): it ends with its paragraph.
            end = text.find("\n\n", j)
            k = end if end >= 0 else len(text)
            inner = text[j + 2:k]
            k -= 2  # so that i = k + 2 resumes right after the paragraph
        else:
            inner = text[j + 2:k]
        parts = _split_top(inner)
        name = parts[0].split(":", 1)[0] if parts[0].upper().startswith("DISPLAYTITLE") else parts[0]
        args = [_expand_templates(p) for p in parts[1:]]
        out.append(_template(name, args))
        i = k + 2


# ── Links ────────────────────────────────────────────────────────────────────

def _links(text: str) -> str:
    out, i = [], 0
    while True:
        j = text.find("[[", i)
        if j < 0:
            out.append(text[i:])
            break
        k = _find_close(text, j, "[[", "]]")
        if k < 0:
            out.append(text[i:])
            break
        out.append(text[i:j])
        parts = _split_top(text[j + 2:k])
        target = parts[0].strip()
        low = target.lower().lstrip(":")
        if low.startswith(("file:", "image:", "category:", "media:")):
            pass
        else:
            label = parts[-1] if len(parts) > 1 else _short_title(target)
            out.append(_links(label))
        i = k + 2
    text = "".join(out)
    text = re.sub(r"\[((?:https?|enfusion)://[^\s\]]+)\s+([^\]]+)\]", r"\2 (\1)", text)
    return re.sub(r"\[((?:https?|enfusion)://[^\s\]]+)\]", r"\1", text)


# ── Tables ───────────────────────────────────────────────────────────────────

def _cell(raw: str) -> str:
    parts = _split_top(raw, "|")
    content = parts[-1] if len(parts) > 1 and re.search(r"\w+\s*=", parts[0]) else raw
    return " ".join(content.split()).replace("|", "\\|")


def _table(body: str) -> str:
    rows: list[list[str]] = []
    header_rows: set[int] = set()
    caption = ""
    current: list[str] | None = None
    for line in body.split("\n"):
        s = line.strip()
        if s.startswith("|+"):
            caption = s[2:].strip()
        elif s.startswith("|-"):
            current = None
        elif s.startswith("!") or s.startswith("|"):
            if current is None:
                current = []
                rows.append(current)
            is_header = s.startswith("!")
            cells = _split_top(s[1:], "!!" if is_header else "||")
            if is_header and len(cells) == 1:
                cells = _split_top(s[1:], "||")
            if is_header:
                header_rows.add(len(rows) - 1)
            current.extend(_cell(c) for c in cells)
        elif current:
            current[-1] = (current[-1] + " " + " ".join(s.split())).strip()
    rows = [r for r in rows if any(c for c in r)]
    if not rows:
        return ""
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    lines = [f"**{caption}**", ""] if caption else []
    if 0 in header_rows or len(rows) == 1:
        head, rest = rows[0], rows[1:]
    else:
        head, rest = [""] * width, rows
    lines.append("| " + " | ".join(head) + " |")
    lines.append("|" + "---|" * width)
    lines += ["| " + " | ".join(r) + " |" for r in rest]
    return "\n" + "\n".join(lines) + "\n"


def _tables(text: str) -> str:
    while True:
        j = text.find("{|")
        if j < 0:
            return text
        k = _find_close(text, j, "{|", "|}")
        if k < 0:
            return text
        inner = text[j + 2:k]
        first_nl = inner.find("\n")
        body = inner[first_nl + 1:] if first_nl >= 0 else ""
        text = text[:j] + _table(_tables(body)) + text[k + 2:]


def _restore_template_tables(text: str) -> str:
    """Turn the {{!}}-written tables back into table syntax.

    A table opened at a line start becomes a real table ({| ... |}); one opened in the
    middle of a line (a table nested in a cell) is flattened, with its rows and its
    closing. Elsewhere a {{!}} stays a literal | (restored at the end of the conversion).
    """
    stack: list[bool] = []  # True = real table, False = flattened
    out = []
    for line in text.split("\n"):
        stripped = line.lstrip(" \t")
        at_start = True
        pieces, i = [], 0
        while i < len(stripped):
            two = stripped[i:i + 2]
            if two == "{" + PIPE:
                real = at_start and (not stack or stack[-1])
                stack.append(real)
                pieces.append("{|" if real else " ")
                i += 2
            elif two == PIPE + "}":
                real = stack.pop() if stack else False
                pieces.append("|}" if real and at_start else " ")
                i += 2
            elif stripped[i] == PIPE and at_start:
                pieces.append("|" if not stack or stack[-1] else " ")
                i += 1
                at_start = False
                if not stack or stack[-1]:
                    # In a real table row, a doubled {{!}} is the cell separator "||".
                    rest = stripped[i:].replace(PIPE + PIPE, "||")
                    if stripped.startswith(PIPE):  # rows written "{{!}} a {{!}}{{!}} b"
                        pieces.append(rest)
                        break
                continue
            else:
                pieces.append(stripped[i])
                i += 1
            at_start = False
        out.append(line[: len(line) - len(stripped)] + "".join(pieces))
    return "\n".join(out)


# ── Lines: lists and headings ────────────────────────────────────────────────

def _lines(text: str) -> str:
    out, counters = [], []
    for line in text.split("\n"):
        m = re.match(r"^([*#:;]+)\s*(.*)$", line)
        if m and not line.startswith("#!"):
            marks, body = m.group(1), m.group(2)
            depth = len(marks)
            counters = counters[:depth] + [0] * (depth - len(counters))
            indent = "  " * (depth - 1)
            last = marks[-1]
            if last == "#":
                counters[depth - 1] += 1
                out.append(f"{indent}{counters[depth - 1]}. {body}")
            elif last == "*":
                out.append(f"{indent}- {body}")
            elif last == ";":
                term, _, rest = body.partition(":")
                out.append(f"{indent}**{term.strip()}**" + (f": {rest.strip()}" if rest else ""))
            else:
                out.append(f"{indent}  {body}")
            continue
        counters = []
        h = re.match(r"^(={1,6})\s*(.*?)\s*\1\s*$", line)
        if h:
            out.append("\n" + "#" * len(h.group(1)) + " " + h.group(2))
            continue
        out.append(line)
    return "\n".join(out)


# ── Whole page ───────────────────────────────────────────────────────────────

def convert(wikitext: str) -> str:
    codes = _Codes()
    text = re.sub(r"<!--.*?-->", "", wikitext, flags=re.S)
    text = _protect_code(text, codes)
    text = re.sub(r"__[A-Z]+__", "", text)
    # Tables written inside templates use {{!}} for |: "{{{!}}" opens one, "{{!}}}" closes it.
    text = text.replace("{{{!}}", "{" + PIPE).replace("{{!}}}", PIPE + "}")
    text = _expand_templates(text)
    text = _restore_template_tables(text)
    text = _links(text)
    text = re.sub(r"<gallery[^>]*>.*?</gallery>", "", text, flags=re.S | re.I)
    text = re.sub(r"<ref[^>/]*/>", "", text, flags=re.I)
    text = re.sub(r"<ref[^>]*>(.*?)</ref>", r" (\1)", text, flags=re.S | re.I)
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
    text = _tables(text)
    text = _lines(text)
    text = re.sub(r"'''''(.+?)'''''", r"***\1***", text)
    text = re.sub(r"'''(.+?)'''", r"**\1**", text)
    text = re.sub(r"''(.+?)''", r"*\1*", text)
    # Remaining HTML-like tags outside code (span, div, spoiler, sup, ...): keep their content.
    text = re.sub(r"</?(?:span|div|spoiler|sup|sub|small|big|center|u|s|del|ins|math|li|ul|ol|p|font|b|i)\b[^>]*>",
                  "", text, flags=re.I)
    text = codes.restore(text).replace(PIPE, "|")
    text = html.unescape(text)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def parse_export(xml_path: Path) -> list[dict]:
    pages = []
    for _, el in ElementTree.iterparse(xml_path):
        if not el.tag.endswith("}page"):
            continue
        ns = el.find("{*}ns").text
        title = el.find("{*}title").text or ""
        node = el.find("{*}revision/{*}text")
        wikitext = (node.text if node is not None else "") or ""
        el.clear()
        if ns != "5050" or title in SKIP_TITLES or len(wikitext) < MIN_LENGTH:
            continue
        content = convert(wikitext)
        if len(content) < MIN_LENGTH:
            continue
        pages.append({"title": _short_title(title), "source": "bistudio-wiki", "content": content,
                      "url": f"{BASE_URL}/{title.replace(' ', '_')}"})
    return pages


def main(argv: list[str]) -> int:
    from gdc_enfusion_mcp import config
    from gdc_enfusion_mcp.backup import backup

    default_out = config.data_dir() / "wiki" / "pages.json"
    parser = argparse.ArgumentParser(
        prog="gdc-enfusion-mcp-wiki-convert",
        description="Convert a BI wiki XML export (Special:Export) into the offline wiki pages. The BI wiki "
                    "pages of the output are replaced, the engine doc pages are kept, and the previous file "
                    "is backed up first. Procedure: docs/data.md.")
    parser.add_argument("export", type=Path, help="the export.xml saved from Special:Export")
    parser.add_argument("out", type=Path, nargs="?", default=default_out,
                        help=f"pages.json to update (default: {default_out})")
    args = parser.parse_args(argv)
    export, out = args.export, args.out
    if not export.is_file():
        parser.error(f"no such file: {export}")
    pages = parse_export(export)
    kept = []
    if out.is_file():
        kept = [p for p in json.loads(out.read_text(encoding="utf-8")) if p.get("source") != "bistudio-wiki"]
        print(f"Backup of the previous pages.json: {backup([out], 'wiki_convert')}")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(kept + pages, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{len(pages)} BI wiki pages + {len(kept)} kept pages written to {out}")
    return 0


def cli() -> None:
    sys.exit(main(sys.argv[1:]))


if __name__ == "__main__":
    cli()
