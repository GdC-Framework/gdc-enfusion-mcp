"""Parser for Enfusion's text serialization (.gproj, .et, .ct, .conf, .layer, .st, .meta, .emat...).

Observed syntax (game .pak files, Workbench-saved projects):

    Type [Name] ["{GUID}"] [: "{GUID}parent.et"] {      a node (header on one line)
    $grp Type [: "parent"] {  { ... } { ... }  }       a group of anonymous entity blocks
    {  ...  }                                          an anonymous block (inside $grp)
    key value [value ...]                              a property, values up to the end of line
    "quoted key" value                                 keys may be quoted
    "value" "value"                                    bare values (e.g. Dependencies { "GUID" })

Values are bare words (identifiers, numbers, 0x80, -1.5e-3, $grp...) or quoted strings.
A property whose value is a node is written "key Type ["{GUID}"] {": it is parsed as a
node whose header holds the key first.

The parser keeps everything as written (strings unquoted, numbers as text); it does not
interpret types.
"""

from __future__ import annotations

from dataclasses import dataclass, field


class EnfusionSyntaxError(ValueError):
    def __init__(self, message: str, line: int):
        super().__init__(f"line {line}: {message}")
        self.line = line


@dataclass
class Token:
    kind: str  # "word", "string", "{", "}", ":"
    text: str
    line: int  # physical line (for messages)
    group: int = 0  # logical line: a "\" at the end of a line continues it


@dataclass
class Node:
    header: list[str]  # header tokens before "{" (or before ":"), strings unquoted
    parent: str | None = None  # what follows ":" in the header
    line: int = 0
    properties: list[tuple[str, list[str]]] = field(default_factory=list)
    values: list[str] = field(default_factory=list)  # bare values
    children: list["Node"] = field(default_factory=list)
    quoted: list[bool] = field(default_factory=list)  # per header token: was it quoted

    @property
    def type(self) -> str:
        """First unquoted header word that is not $grp ("" for an anonymous block)."""
        words = [h for h, q in zip(self.header, self.quoted) if not q and h != "$grp"]
        return words[0] if words else ""

    @property
    def is_group(self) -> bool:
        return bool(self.header) and self.header[0] == "$grp"

    def get(self, key: str) -> str | None:
        """First value of the first property named `key`."""
        for k, vals in self.properties:
            if k == key:
                return vals[0] if vals else ""
        return None

    def child(self, type_or_key: str) -> "Node | None":
        for c in self.children:
            if c.header and c.header[0] == type_or_key or c.type == type_or_key:
                return c
        return None

    def walk(self):
        yield self
        for c in self.children:
            yield from c.walk()


def tokenize(text: str) -> list[Token]:
    """Split into tokens. In strings only \\" is an escape (Workbench does not escape
    backslashes: "\\\\" is two literal backslashes, "\\\\\\"" a backslash then a quote).
    Outside strings, a "\\" ending a line continues the logical line."""
    tokens: list[Token] = []
    i, line, group, n = 0, 1, 1, len(text)
    start = 0  # string start line, for messages
    while i < n:
        c = text[i]
        if c == "\n":
            line += 1
            group += 1
            i += 1
        elif c in " \t\r﻿":
            i += 1
        elif c == "\\" and text[i + 1:i + 3].lstrip("\r").startswith("\n"):
            # Line continuation: skip to after the newline without starting a new logical line.
            i = text.index("\n", i) + 1
            line += 1
        elif c == "/" and text.startswith("//", i):
            j = text.find("\n", i)
            i = n if j < 0 else j
        elif c in "{}:":
            tokens.append(Token(c, c, line, group))
            i += 1
        elif c == '"':
            j, buf, start = i + 1, [], line
            while j < n and text[j] != '"':
                if text[j] == "\\" and j + 1 < n and text[j + 1] == '"':
                    buf.append('"')
                    j += 2
                    continue
                if text[j] == "\n":
                    line += 1
                buf.append(text[j])
                j += 1
            if j >= n:
                raise EnfusionSyntaxError("unterminated string", start)
            tokens.append(Token("string", "".join(buf), start, group))
            i = j + 1
        else:
            j = i
            while j < n and text[j] not in ' \t\r\n{}:"':
                j += 1
            tokens.append(Token("word", text[i:j], line, group))
            i = j
    return tokens


def parse(text: str, strict: bool = True) -> Node:
    """Parse a whole file. Returns a synthetic root node holding the top-level content.

    strict=False closes the blocks still open at the end of the file instead of failing
    (Workbench loads such truncated files, e.g. some .emat of the base game).
    """
    tokens = tokenize(text)
    root = Node(header=[], line=0)
    pos = _parse_body(tokens, 0, root, top=True, strict=strict)
    if pos != len(tokens):
        raise EnfusionSyntaxError("unexpected '}'", tokens[pos].line)
    return root


def _parse_body(tokens: list[Token], pos: int, node: Node, top: bool = False, strict: bool = True) -> int:
    n = len(tokens)
    while pos < n:
        t = tokens[pos]
        if t.kind == "}":
            if top:
                return pos
            return pos + 1
        if t.kind == "{":  # anonymous block
            child = Node(header=[], line=t.line)
            pos = _parse_body(tokens, pos + 1, child, strict=strict)
            node.children.append(child)
            continue
        # Collect the statement: tokens on the same line as t, up to "{" or end of line.
        line, group = t.line, t.group
        stmt: list[Token] = []
        while pos < n and tokens[pos].group == group and tokens[pos].kind not in "{}":
            stmt.append(tokens[pos])
            pos += 1
        if pos < n and tokens[pos].kind == "{" and tokens[pos].group == group:
            header, quoted, parent, i = [], [], None, 0
            while i < len(stmt):
                s = stmt[i]
                if s.kind == ":":
                    rest = stmt[i + 1:]
                    if len(rest) != 1:
                        raise EnfusionSyntaxError("expected one value after ':'", s.line)
                    parent = rest[0].text
                    break
                header.append(s.text)
                quoted.append(s.kind == "string")
                i += 1
            child = Node(header=header, quoted=quoted, parent=parent, line=line)
            pos = _parse_body(tokens, pos + 1, child, strict=strict)
            node.children.append(child)
            continue
        if any(s.kind == ":" for s in stmt):
            raise EnfusionSyntaxError("':' outside a node header", line)
        if all(s.kind == "string" for s in stmt):
            node.values.extend(s.text for s in stmt)
        else:
            node.properties.append((stmt[0].text, [s.text for s in stmt[1:]]))
    if not top and strict:
        raise EnfusionSyntaxError(f"missing '}}' for the block opened line {node.line}", tokens[-1].line if tokens else 0)
    return pos
