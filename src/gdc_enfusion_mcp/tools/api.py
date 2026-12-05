"""Block 3: Enforce script API (engine and Arma Reforger classes).

Data: <data>/api/enfusion-classes.json and arma-classes.json (lists of classes with
name, source, brief, description, parents, children, group, sourceFile, methods,
protectedMethods, staticMethods, enums, properties, protectedProperties, docsUrl),
groups.json, and enums.json (script enums: name, source, file, description, values).
Produced by `python -m gdc_enfusion_mcp.api_scrape` (Doxygen docs of the Tools + game scripts).

Search scoring and result order reproduce the TS server (src/index/search-engine.ts).
Differences: a class name present in both sources keeps both classes (the TS server kept
only the arma one); real script enums come from enums.json (the Doxygen docs have none),
enum-like classes (no methods, 4+ properties) are still offered as such.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from gdc_enfusion_mcp import config

READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=False)
SOURCE_LABELS = {"enfusion": "Enfusion engine", "arma": "Arma Reforger"}
METHOD_KINDS = ("methods", "protectedMethods", "staticMethods")
PROPERTY_KINDS = ("properties", "protectedProperties")
EVENT_RE = re.compile(r"^(EOn|On)[A-Z]")
COMPONENT_BASES = ("ScriptComponent", "GenericComponent", "GameComponent", "ScriptGameComponent")
CATEGORIES = ("character", "vehicle", "weapon", "damage", "inventory", "ai", "ui", "editor", "camera", "sound", "general")

Source = Literal["enfusion", "arma", "all"]


@dataclass(frozen=True, slots=True)
class Member:
    cls: dict  # owning class
    kind: str  # methods, protectedMethods, staticMethods, properties, protectedProperties, enum-like
    info: dict  # method / property / synthetic enum


@dataclass
class ApiIndex:
    classes: list[dict]
    # lowercase name -> classes with that name, enfusion first
    by_name: dict[str, list[dict]] = field(default_factory=dict)
    methods: dict[str, list[Member]] = field(default_factory=dict)
    properties: dict[str, list[Member]] = field(default_factory=dict)
    enums: dict[str, list[Member]] = field(default_factory=dict)
    groups: dict[str, dict] = field(default_factory=dict)
    components: list[dict] = field(default_factory=list)

    def lookup(self, name: str) -> dict | None:
        """Class used to walk inheritance: like the TS server, the last loaded version wins."""
        versions = self.by_name.get(name.lower())
        return versions[-1] if versions else None


def _members(cls: dict, kinds: tuple[str, ...]) -> list[tuple[str, dict]]:
    return [(k, m) for k in kinds for m in cls.get(k) or []]


def build(classes: list[dict], groups: list[dict], script_enums: list[dict] = ()) -> ApiIndex:
    idx = ApiIndex(classes)
    idx.groups = {g["name"].lower(): g for g in groups}
    for e in script_enums:
        owner = {"name": e["name"], "source": e.get("source", ""), "group": "", "brief": e.get("description", ""),
                 "global_enum": True, "file": e.get("file", "")}
        entry = Member(owner, "enum", {"name": e["name"], "description": e.get("description", ""), "values": e["values"]})
        idx.enums.setdefault(e["name"].lower(), []).append(entry)
        for v in e["values"]:
            lst = idx.enums.setdefault(v["name"].lower(), [])
            if not any(x.info["name"] == e["name"] for x in lst):
                lst.append(entry)
    for cls in classes:
        idx.by_name.setdefault(cls["name"].lower(), []).append(cls)
        for kind, m in _members(cls, METHOD_KINDS):
            idx.methods.setdefault(m["name"].lower(), []).append(Member(cls, kind, m))
        for kind, p in _members(cls, PROPERTY_KINDS):
            idx.properties.setdefault(p["name"].lower(), []).append(Member(cls, kind, p))
        for e in cls.get("enums") or []:
            entry = Member(cls, "enum", e)
            idx.enums.setdefault(e["name"].lower(), []).append(entry)
            for v in e["values"]:
                lst = idx.enums.setdefault(v["name"].lower(), [])
                if not any(x.info["name"] == e["name"] and x.cls["name"] == cls["name"] for x in lst):
                    lst.append(entry)
    for cls in classes:
        props = [p for _, p in _members(cls, PROPERTY_KINDS)]
        if _members(cls, METHOD_KINDS) or len(props) < 4:
            continue
        synthetic = {
            "name": cls["name"],
            "description": f"[Enum-like class] {cls['brief'] or 'Static constant values'}",
            "values": [{"name": p["name"], "value": "", "description": p["type"]} for p in props],
        }
        entry = Member(cls, "enum-like", synthetic)
        idx.enums.setdefault(cls["name"].lower(), []).append(entry)
        for p in props:
            lst = idx.enums.setdefault(p["name"].lower(), [])
            if not any(x.info["name"] == synthetic["name"] and x.cls["name"] == cls["name"] for x in lst):
                lst.append(entry)

    names: dict[str, None] = {}
    for base in COMPONENT_BASES:
        if base.lower() in idx.by_name:
            names.update(dict.fromkeys(n.lower() for n in descendants(idx, base)))
    for cls in classes:
        if cls["name"].endswith("Component") and not cls["name"].endswith("ComponentClass"):
            names[cls["name"].lower()] = None
    idx.components = [idx.lookup(n) for n in names if idx.lookup(n)]
    return idx


@lru_cache(maxsize=2)
def load(data_dir: str) -> ApiIndex:
    api = Path(data_dir) / "api"
    try:
        classes = []
        for name in ("enfusion-classes.json", "arma-classes.json"):
            classes += json.loads((api / name).read_text(encoding="utf-8"))
        groups = json.loads((api / "groups.json").read_text(encoding="utf-8"))
        enums = json.loads((api / "enums.json").read_text(encoding="utf-8")) if (api / "enums.json").is_file() else []
    except FileNotFoundError as e:
        raise ToolError(f"No API data in {api}: {config.API_SCRAPE_HINT}. "
                        "ENFUSION_DATA_DIR sets another data folder.") from e
    except (OSError, ValueError) as e:
        raise ToolError(f"API data not readable in {api} ({e}): {config.API_SCRAPE_HINT}.") from e
    return build(classes, groups, enums)


def _index() -> ApiIndex:
    return load(str(config.data_dir()))


# ── Inheritance ──────────────────────────────────────────────────────────────

def chain(idx: ApiIndex, name: str, start: dict | None = None) -> list[str]:
    """[root, ..., parent, name], following the first parent (as the TS server).

    `start` is the class to begin with, for a name defined by both sources.
    """
    out, seen, cur = [name], {name.lower()}, name
    while True:
        cls = start or idx.lookup(cur)
        start = None
        if not cls or not cls["parents"]:
            return out
        parent = cls["parents"][0]
        if parent.lower() in seen:
            return out
        seen.add(parent.lower())
        out.insert(0, parent)
        cur = parent


def descendants(idx: ApiIndex, name: str) -> list[str]:
    out, seen = [], set()

    def walk(n: str) -> None:
        cls = idx.lookup(n)
        if not cls:
            return
        for child in cls["children"]:
            if child.lower() in seen:
                continue
            seen.add(child.lower())
            out.append(child)
            walk(child)

    walk(name)
    return out


# ── Search (same scores and order as the TS server) ──────────────────────────

def _name_score(name: str, q: str) -> int:
    if name == q:
        return 100
    if name.startswith(q):
        return 80
    if q in name:
        return 60
    return 0


def _keep(src: str, source: str) -> bool:
    return source == "all" or src == source


def search_classes(idx: ApiIndex, query: str, source: str = "all", limit: int = 10) -> list[dict]:
    q = query.lower()
    hits = []
    for versions in idx.by_name.values():
        for cls in versions:
            if not _keep(cls["source"], source):
                continue
            score = _name_score(cls["name"].lower(), q)
            if not score:
                score = 30 if q in cls["brief"].lower() else 20 if q in cls["description"].lower() else 0
            if score:
                hits.append((score, cls))
    hits.sort(key=lambda h: -h[0])
    return [c for _, c in hits[:limit]]


def _search_members(table: dict[str, list[Member]], query: str, source: str, limit: int, dedup: bool = False) -> list[Member]:
    q = query.lower()
    hits, seen = [], set()
    for key, entries in table.items():
        score = _name_score(key, q)
        if not score:
            continue
        for m in entries:
            if not _keep(m.cls["source"], source):
                continue
            if dedup:
                k = (m.cls["name"], m.info["name"])
                if k in seen:
                    continue
                seen.add(k)
            hits.append((score, m))
    hits.sort(key=lambda h: -h[0])
    return [m for _, m in hits[:limit]]


def search_methods(idx, query, source="all", limit=10):
    return _search_members(idx.methods, query, source, limit)


def search_properties(idx, query, source="all", limit=10):
    return _search_members(idx.properties, query, source, limit)


def search_enums(idx, query, source="all", limit=10):
    return _search_members(idx.enums, query, source, limit, dedup=True)


def search_any(idx: ApiIndex, query: str, source: str = "all", limit: int = 10) -> list[tuple[str, object]]:
    q = query.lower()
    combined = [(100 if c["name"].lower() == q else 50, "class", c) for c in search_classes(idx, query, source, limit)]
    combined += [(90 if m.info["name"].lower() == q else 40, "method", m) for m in search_methods(idx, query, source, limit)]
    combined += [(95 if m.info["name"].lower() == q else 45, "enum", m) for m in search_enums(idx, query, source, limit)]
    combined += [(85 if m.info["name"].lower() == q else 35, "property", m) for m in search_properties(idx, query, source, limit)]
    combined.sort(key=lambda h: -h[0])
    return [(kind, item) for _, kind, item in combined[:limit]]


# ── Formatting ───────────────────────────────────────────────────────────────

def _where(cls: dict) -> str:
    return cls["source"] + (f", {cls['group']}" if cls["group"] else "")


def _desc(text: str) -> str:
    return f" — {text}" if text else ""


def _line(kind: str, item) -> str:
    if kind == "class":
        return f"class     {item['name']} ({_where(item)}){_desc(_one_line(item['brief']))}"
    m: Member = item
    if kind == "method":
        static = "static " if m.kind == "staticMethods" else "protected " if m.kind == "protectedMethods" else ""
        return f"method    {m.cls['name']}.{static}{m.info['signature']} ({_where(m.cls)}){_desc(_one_line(m.info['description']))}"
    if kind == "property":
        prot = "protected " if m.kind == "protectedProperties" else ""
        return f"property  {m.cls['name']}.{prot}{m.info['name']} : {m.info['type']} ({_where(m.cls)}){_desc(_one_line(m.info['description']))}"
    values = ", ".join(v["name"] for v in m.info["values"][:8]) + (", ..." if len(m.info["values"]) > 8 else "")
    label = "enum-like" if m.kind == "enum-like" else "enum     "
    owner = "" if m.kind == "enum-like" or m.cls.get("global_enum") else f"{m.cls['name']}."
    where = f"{m.cls['source']}, {m.cls['file']}" if m.cls.get("global_enum") else _where(m.cls)
    return f"{label} {owner}{m.info['name']} {{ {values} }} ({where})"


def format_search(idx: ApiIndex, query: str, type: str = "any", source: str = "all", limit: int = 10) -> str:
    if not query.strip():
        raise ToolError("Empty query.")
    if type == "any":
        results = search_any(idx, query, source, limit)
    else:
        fn = {"class": search_classes, "method": search_methods, "enum": search_enums, "property": search_properties}[type]
        results = [(type, r) for r in fn(idx, query, source, limit)]
    if not results:
        return f'No {"result" if type == "any" else type} found for "{query}".'
    lines = [f'{len(results)} result{"s" if len(results) != 1 else ""} for "{query}" (use api_class for a full class):', ""]
    lines += [_line(kind, item) for kind, item in results]
    return "\n".join(lines)


def _member_lines(items: list[dict], prop: bool) -> list[str]:
    if prop:
        return [f"- {p['type']} {p['name']}{_desc(p['description'])}" for p in items]
    return [f"- {m['signature']}{_desc(m['description'])}" for m in items]


SECTIONS = (
    ("staticMethods", "Static methods", False), ("methods", "Public methods", False),
    ("protectedMethods", "Protected methods", False), ("properties", "Public properties", True),
    ("protectedProperties", "Protected properties", True),
)


def format_class(idx: ApiIndex, name: str, source: str | None = None, inherited_levels: int = 3) -> str:
    versions = [c for c in idx.by_name.get(name.lower(), []) if not source or c["source"] == source]
    if not versions:
        enum = next((m for m in idx.enums.get(name.lower(), []) if m.cls.get("global_enum")
                     and m.info["name"].lower() == name.lower()), None)
        if enum:
            lines = [f"## enum {enum.info['name']}", f"Source: {SOURCE_LABELS.get(enum.cls['source'], '')} scripts "
                     f"({enum.cls['source']}), {enum.cls['file']}"]
            if enum.info["description"]:
                lines += ["", enum.info["description"]]
            lines += ["", f"### Values ({len(enum.info['values'])})"]
            lines += [f"- {v['name']}{' = ' + v['value'] if v['value'] else ''}{_desc(v['description'])}"
                      for v in enum.info["values"]]
            return "\n".join(lines)
        hint = [c["name"] for c in search_classes(idx, name, source or "all", 5)]
        raise ToolError(f'No class "{name}"' + (f" in source {source}" if source else "") + "."
                        + (f" Closest: {', '.join(hint)}." if hint else ""))
    # A name defined by both sources: the two pages complement each other, show both.
    return "\n\n---\n\n".join(_format_one(idx, c, inherited_levels, len(versions) > 1) for c in versions)


def _one_line(text: str) -> str:
    """Brief text on one line, without the Doxygen "More..." link."""
    return " ".join(text.replace("More...", "").split())


def _format_one(idx: ApiIndex, cls: dict, inherited_levels: int, both: bool) -> str:
    lines = [f"## {cls['name']}", f"Source: {SOURCE_LABELS[cls['source']]} API ({cls['source']})"]
    if both:
        lines.append("This name is defined by both sources; both pages are shown.")
    if cls["group"]:
        lines.append(f"Group: {cls['group']}")
    ancestry = chain(idx, cls["name"], cls)
    if len(ancestry) > 1:
        lines.append("Inheritance: " + " > ".join(ancestry))
    if len(cls["parents"]) > 1:
        lines.append(f"Parents: {', '.join(cls['parents'])}")
    if cls["children"]:
        lines.append(f"Direct subclasses ({len(cls['children'])}): {', '.join(cls['children'])}")
    if cls["brief"]:
        lines += ["", _one_line(cls["brief"])]
    if cls["description"] and cls["description"] != cls["brief"]:
        lines += ["", cls["description"]]
    for e in cls.get("enums") or []:
        lines += ["", f"### Enum {e['name']}{_desc(e['description'])}"]
        lines += [f"- {v['name']}{' = ' + v['value'] if v['value'] else ''}{_desc(v['description'])}" for v in e["values"]]
    for key, title, prop in SECTIONS:
        items = cls.get(key) or []
        if items:
            lines += ["", f"### {title} ({len(items)})"] + _member_lines(items, prop)

    ancestors = ancestry[:-1][::-1][:inherited_levels]
    for anc in ancestors:
        a = idx.lookup(anc)
        if not a:
            lines += ["", f"### Inherited from {anc} (not in the API data)"]
            continue
        methods = [m for k in METHOD_KINDS for m in a.get(k) or []]
        props = [p for k in PROPERTY_KINDS for p in a.get(k) or []]
        lines += ["", f"### Inherited from {a['name']} ({a['source']}): {len(methods)} methods, {len(props)} properties"]
        lines += _member_lines(methods, False) + _member_lines(props, True)
    if len(ancestry) - 1 > len(ancestors):
        lines += ["", f"({len(ancestry) - 1 - len(ancestors)} more ancestors not shown: raise inherited_levels)"]

    group = idx.groups.get(cls["group"].lower()) if cls["group"] else None
    if group:
        siblings = [n for n in group["classes"] if n != cls["name"]]
        if siblings:
            more = f", ... ({len(siblings) - 30} more)" if len(siblings) > 30 else ""
            lines += ["", f"### Other classes in group {group['name']} ({len(siblings)})", ", ".join(siblings[:30]) + more]
    if cls["sourceFile"]:
        lines += ["", f"Source file: {cls['sourceFile']}"]
    if cls["docsUrl"]:
        lines.append(f"Docs: {cls['docsUrl']}")
    return "\n".join(lines)


# ── Components ───────────────────────────────────────────────────────────────

def categories(cls: dict) -> list[str]:
    name, group = cls["name"].lower(), (cls["group"] or "").lower()
    c = f"{name} {group}"
    out = []
    if "character" in c: out.append("character")
    if "vehicle" in c: out.append("vehicle")
    if "weapon" in c: out.append("weapon")
    if "damage" in c or "hitzone" in c: out.append("damage")
    if "inventory" in c or "storage" in c: out.append("inventory")
    if ("aigroup" in c or "aibehavior" in c or "aicomponent" in c or re.search(r"\bai[A-Z_]", cls["name"])
            or re.search(r"\bai\b", group)):
        out.append("ai")
    if any(w in c for w in ("widget", "layout", "hud", "menu")): out.append("ui")
    if "editor" in c or "workbench" in c: out.append("editor")
    if "camera" in c: out.append("camera")
    if "sound" in c or "audio" in c: out.append("sound")
    return out or ["general"]


def event_handlers(cls: dict) -> list[dict]:
    return [m for k in ("methods", "protectedMethods") for m in cls.get(k) or [] if EVENT_RE.match(m["name"])]


def search_components(idx: ApiIndex, query: str | None = None, category: str = "any", event: str | None = None,
                      source: str = "all", limit: int = 20) -> list[tuple[dict, list[str], list[dict]]]:
    q = query.lower() if query else None
    ev = event.lower() if event else None
    hits = []
    for cls in idx.components:
        if not _keep(cls["source"], source):
            continue
        cats = categories(cls)
        if category != "any" and category not in cats:
            continue
        handlers = event_handlers(cls)
        if ev and not any(ev in h["name"].lower() for h in handlers):
            continue
        if q:
            score = _name_score(cls["name"].lower(), q)
            if not score:
                score = 30 if q in cls["brief"].lower() else 20 if q in cls["description"].lower() else 0
            if not score:
                continue
        else:
            score = 10
        hits.append((score, cls, cats, handlers))
    hits.sort(key=lambda h: (-h[0], h[1]["name"].casefold()))
    return [(c, cats, hs) for _, c, cats, hs in hits[:limit]]


def format_components(idx: ApiIndex, query=None, category="any", event=None, source="all", limit=20) -> str:
    results = search_components(idx, query, category, event, source, limit)
    if not results:
        return "No component found. Try a shorter query or fewer filters."
    lines = [f"{len(results)} component{'s' if len(results) != 1 else ''} (use api_class for a full class):"]
    for cls, cats, handlers in results:
        lines += ["", f"## {cls['name']} ({_where(cls)}) [{', '.join(cats)}]"]
        if cls["parents"]:
            lines.append(f"Extends: {', '.join(cls['parents'])}")
        if cls["brief"]:
            lines.append(_one_line(cls["brief"]))
        if handlers:
            lines.append(f"Event handlers: {', '.join(h['name'] for h in handlers)}")
    return "\n".join(lines)


def register(server: MCPServer) -> None:
    @server.tool(annotations=READ_ONLY)
    def api_search(
        query: Annotated[str, Field(description="Class, method or property name, or a keyword (case-insensitive).")],
        type: Annotated[Literal["class", "method", "property", "enum", "any"], Field(description="Kind of item to search.")] = "any",
        source: Annotated[Source, Field(description="enfusion = engine API, arma = Arma Reforger game API.")] = "all",
        limit: Annotated[int, Field(ge=1, le=50, description="Maximum results.")] = 10,
    ) -> str:
        """Search the Enforce script API (engine + Arma Reforger) and list matching items, one line each.

        Names score exact > prefix > substring; classes also match their brief (then
        full) description. type 'enum' finds the script enums (read from the game's scripts)
        and enum-like classes (no methods, 4+ properties). Use api_class to read
        one class in full.
        """
        return format_search(_index(), query, type, source, limit)

    @server.tool(annotations=READ_ONLY)
    def api_class(
        name: Annotated[str, Field(description="Exact class name, case-insensitive, e.g. 'SCR_BaseGameMode'.")],
        source: Annotated[Literal["enfusion", "arma"] | None, Field(description="Pick this source when both define the name.")] = None,
        inherited_levels: Annotated[int, Field(ge=0, le=50, description="How many ancestors' members to list (nearest first).")] = 3,
    ) -> str:
        """Read one API class (or one script enum, with its values) in full: inheritance chain, subclasses, description, all methods
        and properties (static, public, protected), the members of its nearest ancestors,
        the other classes of its group, and its documentation link.
        """
        return format_class(_index(), name, source, inherited_levels)

    @server.tool(annotations=READ_ONLY)
    def component_search(
        query: Annotated[str | None, Field(description="Component name or keyword.")] = None,
        category: Annotated[Literal[CATEGORIES + ("any",)], Field(description="Category guessed from the class name and group.")] = "any",  # type: ignore[valid-type]
        event: Annotated[str | None, Field(description="Keep components with an event handler containing this text, e.g. 'EOnFrame'.")] = None,
        source: Annotated[Source, Field(description="enfusion, arma or all.")] = "all",
        limit: Annotated[int, Field(ge=1, le=50, description="Maximum results.")] = 20,
    ) -> str:
        """List entity components (ScriptComponent/GenericComponent/GameComponent descendants, plus
        classes named *Component) with their guessed categories and event handlers (On*/EOn* methods).

        Categories are guessed from keywords in the class name and group. Use
        api_class to read one component in full.
        """
        return format_components(_index(), query, category, event, source, limit)
