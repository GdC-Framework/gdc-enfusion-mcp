"""Regenerate the Enforce API data from the Doxygen docs shipped with Arma Reforger Tools,
and the script enums from the game's .pak files.

Usage:
    gdc-enfusion-mcp-api-scrape [--dry-run <file>]   (or python -m gdc_enfusion_mcp.api_scrape)

Inputs:
    <Tools>/Workbench/docs/EnfusionScriptAPI[Public]/html   engine API (+ Page_*.html tutorials)
    <Tools>/Workbench/docs/ArmaReforgerScriptAPIPublic/html game API
    <game>/addons/*/*.pak                                    script sources (enums)
Outputs (in <ENFUSION_DATA_DIR>/, backed up first):
    api/enfusion-classes.json, api/arma-classes.json, api/hierarchy.json, api/groups.json,
    api/enums.json (new), wiki/pages.json (the "enfusion" pages are replaced, the others kept).

Fixes over the TS scraper:
- a method's name is the text of the FIRST link of its signature cell (the TS joined every
  link: "OnGameModeEnd" + "SCR_GameModeEndData" gave "OnGameModeEndSCR_GameModeEndData");
- inherited members ("... inherited from X" rows) are not listed as the class's own members;
- parameters are split on top-level commas (generic types such as map<string, int> kept);
- parents and children come from hierarchy.html, not from the pixel coordinates of the
  inheritance diagram's image map;
- detailed descriptions are matched to members by anchor (overloads kept apart);
- "Examples" lists of build-machine paths (D:/jenkins/...) are removed from descriptions;
- script enums, absent from the public Doxygen pages, are read from the game's .c sources.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

import lxml.html

from gdc_enfusion_mcp import config
from gdc_enfusion_mcp.backup import backup
from gdc_enfusion_mcp.formats import pak
from gdc_enfusion_mcp.game import data
from gdc_enfusion_mcp.workbench import local

DOCS_URL = "https://community.bistudio.com/wikidata/external-data/arma-reforger/{folder}/{file}"
JENKINS = re.compile(r"\s*Examples\s*(?:[A-Z]:/jenkins/\S+\s*)+|[A-Z]:/jenkins/\S+")


def docs_dirs() -> dict[str, tuple[Path, str]]:
    """source -> (html folder, docs folder name for URLs); the most recent engine docs win."""
    root = local.tools_path() / "Workbench" / "docs"
    out = {}
    engine = [root / n / "html" for n in ("EnfusionScriptAPI", "EnfusionScriptAPIPublic")]
    engine = [d for d in engine if (d / "annotated.html").is_file()]
    if engine:
        best = max(engine, key=lambda d: (d / "annotated.html").stat().st_mtime)
        out["enfusion"] = (best, "EnfusionScriptAPIPublic")
    arma = root / "ArmaReforgerScriptAPIPublic" / "html"
    if (arma / "annotated.html").is_file():
        out["arma"] = (arma, "ArmaReforgerScriptAPIPublic")
    return out


def _text(el) -> str:
    return " ".join(el.text_content().split()) if el is not None else ""


BLOCKS = ("p", "dl", "dt", "dd", "li", "ul", "ol", "br", "div", "td", "th", "tr", "table", "h1", "h2", "h3", "h4", "pre")


def _block_text(el) -> str:
    """Text of a documentation block, with a space after each block element (Doxygen writes
    "<dt>Returns</dt><dd>Text</dd>": text_content() alone gives "ReturnsText")."""
    if el is None:
        return ""
    for e in el.iter(*BLOCKS):
        e.tail = " " + (e.tail or "")
    return " ".join(el.text_content().split())


def _clean_desc(text: str) -> str:
    return JENKINS.sub(" ", text).strip()


def split_params(inside: str) -> list[dict]:
    parts, depth, cur = [], 0, []
    for ch in inside:
        if ch in "<([":
            depth += 1
        elif ch in ">)]":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    parts.append("".join(cur))
    params = []
    for p in (x.strip() for x in parts):
        if not p:
            continue
        default = ""
        if "=" in p:
            p, default = (s.strip() for s in p.split("=", 1))
        tokens = p.split()
        if len(tokens) >= 2:
            params.append({"name": tokens[-1], "type": " ".join(tokens[:-1]), "defaultValue": default})
        else:
            params.append({"name": "", "type": p, "defaultValue": default})
    return params


def _details(doc) -> dict[str, str]:
    """Anchor id -> detailed documentation text of that member."""
    out = {}
    for h2 in doc.xpath('//h2[@class="memtitle"]'):
        anchor = h2.getprevious()
        memdoc = h2.getnext()
        while memdoc is not None and memdoc.get("class") != "memitem":
            memdoc = memdoc.getnext()
        if anchor is None or anchor.get("id") is None or memdoc is None:
            continue
        body = memdoc.xpath('.//div[@class="memdoc"]')
        if body:
            out[anchor.get("id")] = _clean_desc(_block_text(body[0]))[:500]
    return out


def _section_rows(doc, section_id: str):
    """Own member rows of one memberdecls section (inherited rows excluded)."""
    heading = doc.xpath(f'//tr[@class="heading"][.//a[@id="{section_id}"]]')
    if not heading:
        return []
    rows = []
    for tr in heading[0].itersiblings():
        cls = tr.get("class") or ""
        if cls == "heading":
            break
        if cls.startswith("memitem:") and "inherit" not in cls.split():
            rows.append(tr)
    return rows


def _desc_for(doc, tr) -> str:
    h = (tr.get("class") or "").split(":", 1)[1].split()[0]
    d = doc.xpath(f'//tr[starts-with(@class, "memdesc:{h}")]/td[@class="mdescRight"]')
    return _clean_desc(_text(d[0])) if d else ""


def _anchor_of(tr) -> str:
    h = (tr.get("class") or "").split(":", 1)[1].split()[0]
    return h


def parse_methods(doc, section_id: str, details: dict[str, str]) -> list[dict]:
    out = []
    for tr in _section_rows(doc, section_id):
        left = _text(tr.find('./td[@class="memItemLeft"]'))
        right_td = tr.find('./td[@class="memItemRight"]')
        if right_td is None:
            continue
        links = right_td.xpath('.//a[contains(concat(" ", @class, " "), " el ")]')
        right = _text(right_td)
        name = _text(links[0]) if links else right.split("(")[0].strip()
        if not name:
            continue
        m = re.search(r"\((.*)\)", right)
        desc = _desc_for(doc, tr)
        detail = details.get(_anchor_of(tr), "")
        if len(detail) > len(desc):
            desc = detail
        out.append({"name": name, "returnType": left, "signature": f"{left} {right}".strip(),
                    "params": split_params(m.group(1)) if m else [], "description": desc})
    return out


def parse_properties(doc, section_id: str) -> list[dict]:
    out = []
    for tr in _section_rows(doc, section_id):
        right_td = tr.find('./td[@class="memItemRight"]')
        if right_td is None:
            continue
        links = right_td.xpath('.//a[contains(concat(" ", @class, " "), " el ")]')
        name = _text(links[0]) if links else _text(right_td)
        if name:
            out.append({"name": name, "type": _text(tr.find('./td[@class="memItemLeft"]')),
                        "description": _desc_for(doc, tr)})
    return out


def parse_class(path: Path, source: str, folder: str) -> dict | None:
    doc = lxml.html.parse(str(path)).getroot()
    # Only the title's own text: Doxygen puts the group block (div.ingroups) inside the title.
    title = "".join(doc.xpath('//div[@class="headertitle"]/div[@class="title"]/text()')).strip()
    name = re.sub(r"\s*(Interface|Class|Struct)( Template)? Reference\s*$", "", title).split("<")[0].strip()
    if not name:
        return None
    group = doc.xpath('string((//div[@class="ingroups"]//a)[1])').strip()
    first_p = doc.xpath('//div[@class="contents"]/p[1]')
    brief = _clean_desc(_text(first_p[0])) if first_p else ""
    description = _clean_desc("\n\n".join(_block_text(t) for t in doc.xpath('//div[@class="textblock"]')))
    details = _details(doc)
    props = parse_properties(doc, "pub-attribs") + parse_properties(doc, "pub-static-attribs")
    return {
        "name": name, "source": source, "brief": brief, "description": description,
        "parents": [], "children": [], "group": group, "sourceFile": "",
        "methods": parse_methods(doc, "pub-methods", details),
        "protectedMethods": parse_methods(doc, "pro-methods", details),
        "staticMethods": parse_methods(doc, "pub-static-methods", details),
        "enums": [],
        "properties": props,
        "protectedProperties": parse_properties(doc, "pro-attribs"),
        "docsUrl": DOCS_URL.format(folder=folder, file=path.name),
    }


def parse_hierarchy(path: Path) -> list[dict]:
    doc = lxml.html.parse(str(path)).getroot()
    nodes: dict[str, dict] = {}
    by_row: dict[str, str] = {}
    for tr in doc.xpath('//table[@class="directory"]//tr[starts-with(@id, "row_")]'):
        link = tr.xpath('.//a[contains(@class, "el")]')
        if not link:
            continue
        name = _text(link[0])
        row = tr.get("id")
        by_row[row] = name
        nodes.setdefault(name, {"name": name, "children": []})
        parent_row = "row_" + "_".join(row[4:].strip("_").split("_")[:-1]) + "_"
        parent = by_row.get(parent_row)
        if parent and name not in nodes[parent]["children"]:
            nodes[parent]["children"].append(name)
    return list(nodes.values())


def parse_group(path: Path) -> dict:
    doc = lxml.html.parse(str(path)).getroot()
    title = doc.xpath('string(//div[@class="headertitle"]/div[@class="title"])').strip()
    classes = []
    for a in doc.xpath('//table[@class="memberdecls"]//a[@href]'):
        href = a.get("href")
        if href.startswith("interface") and href.endswith(".html"):
            n = _text(a)
            if n and n not in classes:
                classes.append(n)
    return {"name": re.sub(r"\s*Module Reference\s*$", "", title), "classes": classes,
            "description": _text(doc.find('.//div[@class="textblock"]'))}


def page_text(path: Path) -> tuple[str, str]:
    """Title and Markdown-like text of a Page_*.html tutorial (headings, lists, code kept)."""
    doc = lxml.html.parse(str(path)).getroot()
    title = doc.xpath('string(//div[@class="headertitle"]/div[@class="title"])').strip()
    out = []

    def walk(el):
        tag = el.tag if isinstance(el.tag, str) else ""
        cls = el.get("class") or ""
        if tag in ("h1", "h2", "h3", "h4"):
            out.append("\n" + "#" * int(tag[1]) + " " + _text(el) + "\n")
            return
        if tag == "pre" or "fragment" in cls:
            lines = [l.text_content() for l in el.xpath('.//div[@class="line"]')] or [el.text_content()]
            out.append("\n```\n" + "\n".join(lines).strip("\n") + "\n```\n")
            return
        if tag == "li":
            out.append("- " + _text(el) + "\n")
            return
        if tag in ("p", "td", "dd", "dt"):
            out.append(_text(el) + "\n\n")
            return
        if tag == "table":
            for tr in el.xpath(".//tr"):
                out.append("| " + " | ".join(_text(c) for c in tr.xpath("./th|./td")) + " |\n")
            out.append("\n")
            return
        for child in el:
            walk(child)

    for block in doc.xpath('//div[@class="contents"]'):
        walk(block)
    text = re.sub(r"\n{3,}", "\n\n", "".join(out)).strip()
    return title, text


# ── Enums from the game's script sources ─────────────────────────────────────

ENUM = re.compile(r"((?:^[ \t]*//[^\n]*\n)*)^[ \t]*enum\s+(\w+)(?:\s*:\s*\w+)?\s*\{(.*?)\}", re.S | re.M)


def parse_enums(source_text: str) -> list[dict]:
    out = []
    for m in ENUM.finditer(source_text):
        doc = " ".join(l.strip().lstrip("/!< ").strip() for l in m.group(1).splitlines() if l.strip())
        values = []
        for raw in m.group(3).split("\n"):
            comment = ""
            if "//" in raw:
                raw, comment = raw.split("//", 1)
                comment = comment.lstrip("/!< ").strip()
            for part in raw.split(","):
                part = re.sub(r"/\*.*?\*/", "", part).strip()
                if not part:
                    continue
                name, _, value = (s.strip() for s in part.partition("="))
                if re.fullmatch(r"\w+", name):
                    values.append({"name": name, "value": value, "description": comment})
        out.append({"name": m.group(2), "description": doc, "values": values})
    return out


def script_enums() -> list[dict]:
    game = data.get(str(config.game_path()))
    out: dict[str, dict] = {}
    for key, versions in sorted(game.files.items()):
        if not (key.startswith("scripts/") and key.endswith(".c")):
            continue
        v = versions[0]
        text = pak.read_file(v.entry).decode("utf-8", "replace")
        if "enum" not in text:
            continue
        for e in parse_enums(text):
            e["source"] = "enfusion" if v.addon == "core" else "arma"
            e["file"] = v.entry.path
            out.setdefault(e["name"], e)
    return sorted(out.values(), key=lambda e: e["name"].lower())


# ── Main ─────────────────────────────────────────────────────────────────────

def scrape() -> dict:
    result: dict = {"classes": {}, "hierarchy": [], "groups": [], "pages": [], "enums": []}
    for source, (html, folder) in docs_dirs().items():
        t = time.time()
        classes = []
        for f in sorted(html.glob("interface*.html")):
            if f.name.endswith("-members.html"):
                continue
            c = parse_class(f, source, folder)
            if c:
                classes.append(c)
        hierarchy = parse_hierarchy(html / "hierarchy.html") if (html / "hierarchy.html").is_file() else []
        parents: dict[str, list[str]] = {}
        children = {n["name"]: n["children"] for n in hierarchy}
        for n in hierarchy:
            for ch in n["children"]:
                parents.setdefault(ch, []).append(n["name"])
        for c in classes:
            c["parents"] = parents.get(c["name"], [])
            c["children"] = children.get(c["name"], [])
        result["classes"][source] = classes
        result["hierarchy"] += hierarchy
        result["groups"] += [parse_group(f) for f in sorted(html.glob("group__*.html"))]
        for f in sorted(html.glob("Page_*.html")):
            title, text = page_text(f)
            if title and len(text) >= 50:
                result["pages"].append({"title": title, "source": source, "content": text,
                                        "url": DOCS_URL.format(folder=folder, file=f.name)})
        print(f"{source}: {len(classes)} classes from {html} in {time.time() - t:.0f} s")
    t = time.time()
    result["enums"] = script_enums()
    print(f"enums: {len(result['enums'])} from the game scripts in {time.time() - t:.0f} s")
    return result


def write(result: dict) -> None:
    root = config.data_dir()
    api, wiki = root / "api", root / "wiki" / "pages.json"
    files = {api / "enfusion-classes.json": result["classes"].get("enfusion", []),
             api / "arma-classes.json": result["classes"].get("arma", []),
             api / "hierarchy.json": result["hierarchy"],
             api / "groups.json": result["groups"],
             api / "enums.json": result["enums"]}
    print("Backup:", backup(list(files) + [wiki], "api_scrape"))
    api.mkdir(parents=True, exist_ok=True)
    wiki.parent.mkdir(parents=True, exist_ok=True)
    for path, content in files.items():
        path.write_text(json.dumps(content, ensure_ascii=False, indent=1), encoding="utf-8")
    kept = []
    if wiki.is_file():
        kept = [p for p in json.loads(wiki.read_text(encoding="utf-8")) if p.get("source") not in ("enfusion", "arma")]
    wiki.write_text(json.dumps(kept + result["pages"], ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Written to {root}: {sum(len(v) for v in result['classes'].values())} classes, "
          f"{len(result['enums'])} enums, {len(result['pages'])} engine pages (+{len(kept)} wiki pages kept)")


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="gdc-enfusion-mcp-api-scrape",
        description="Build the Enforce API data (classes, enums, engine doc pages) from the documentation "
                    "installed with Arma Reforger Tools and the game's scripts. Takes a few minutes; the "
                    f"replaced files are backed up first. Output: {config.data_dir()}")
    parser.add_argument("--dry-run", metavar="FILE", type=Path,
                        help="write the result to FILE instead of replacing the data, to compare")
    args = parser.parse_args(argv)
    result = scrape()
    if args.dry_run:
        args.dry_run.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
        print("Dry run written to", args.dry_run)
        return 0
    write(result)
    return 0


def cli() -> None:
    sys.exit(main(sys.argv[1:]))


if __name__ == "__main__":
    cli()
