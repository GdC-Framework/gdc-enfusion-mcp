"""mod_conflicts: conflicts between the mods of a list, in the order the game loads them.

Load order: the order of the list (a server config's game.mods, or mods given in order), each mod
preceded by its dependencies not loaded yet, recursively (dependencies in .gproj order). This is how
the game and the dedicated server resolve it (checked against the "Loaded addons" lines of server logs
for the GDC modset). Base game addons are left out.

Two kinds of conflict:
- methods: the same method of the same class overridden in a modded class by several mods, at least one
  of them without calling super. The last loaded mod's override runs first; the chain stops at the first
  override that does not call super, and the overrides loaded before it never run.
- files: the same resource path in several mods, with different contents. Formats the engine merges as
  property deltas (prefabs, configs, layouts) conflict only where two mods set the same property of the
  same object to different values; other files (materials, particles, animation graphs, scripts...) are
  replaced whole by the last loaded mod.

The super detection is textual: a conditional call to super counts as a call.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated, Callable

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from gdc_enfusion_mcp.formats import pak
from gdc_enfusion_mcp.game.addons import Addon, known_addons, read_gproj
from gdc_enfusion_mcp.game.data import normalize
from gdc_enfusion_mcp.tools import addon
from gdc_enfusion_mcp.tools.addon import Profile
from gdc_enfusion_mcp.tools.project import walk_files
from gdc_enfusion_mcp.tools.validate import COMMENTS

READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=False)

# Formats written as property deltas over the parent resource, merged by the engine
MERGED_EXTENSIONS = (".et", ".conf", ".layout", ".ct")
# Not game resources, project bookkeeping every mod has, or test worlds shipped by mistake
SKIPPED_EXTENSIONS = (".meta", ".md", ".gproj", ".rdb", ".txt", ".json", ".gitignore", ".ent", ".layer")
MODDED_CLASS = re.compile(r"\bmodded\s+class\s+(\w+)[^{;]*\{")
METHOD = re.compile(r"\boverride\s+(?:(?:protected|private|static|proto|native|sealed)\s+)*[\w<>,\s]+?\s+(\w+)\s*\([^)]*\)\s*\{", re.S)
GUID = re.compile(r"^\{?([0-9A-Fa-f]{16})\}?$")


# ── Mods and their files ─────────────────────────────────────────────────────

@dataclass
class Source:
    guid: str
    name: str
    label: str
    dependencies: tuple[str, ...]
    lister: Callable[[], dict[str, tuple[str, Callable[[], bytes]]]]
    _files: dict | None = field(default=None, repr=False)

    def files(self) -> dict[str, tuple[str, Callable[[], bytes]]]:
        """{normalized path: (path, reader)}"""
        if self._files is None:
            self._files = self.lister()
        return self._files

    def text(self, key: str) -> str:
        return self.files()[key][1]().decode("utf-8-sig", "replace")


def _local_source(a: Addon) -> Source:
    root = a.path.parent

    def lister():
        out = {}
        for f in walk_files(root):
            rel = f.relative_to(root).as_posix()
            out.setdefault(normalize(rel), (rel, lambda f=f: f.read_bytes()))
        return out

    return Source(a.guid, a.title or a.id, f"{a.title or a.id} [local project]", tuple(d for d in a.dependencies if d), lister)


def _downloaded_source(m: addon.Mod) -> Source:
    def lister():
        return {k: (e.path, lambda e=e: pak.read_file(e)) for k, e in addon.files_of(m).files.items()}

    gproj = next(iter(sorted(m.folder.glob("*.gproj"))), None)
    a = read_gproj(gproj) if gproj else None
    return Source(m.guid, m.name, m.label, tuple(d for d in a.dependencies if d) if a else (), lister)


class Catalog:
    """The mods of this machine by GUID: local projects first (their files are the ones being worked on),
    then the downloaded copy of the chosen profile."""

    def __init__(self, profile: Profile):
        self.addons = known_addons()
        self.downloaded = {m.guid: m for m in addon.select(addon.all_mods(), profile) if m.guid}
        self.base = {g for g, a in self.addons.items() if a.kind == "base game"}
        self.given: dict[str, addon.Mod] = {}  # mod folders given by path, and the folders next to them
        self._sources: dict[str, Source | None] = {}

    def source(self, guid: str) -> Source | None:
        if guid not in self._sources:
            a = self.addons.get(guid)
            if guid in self.given:
                self._sources[guid] = _downloaded_source(self.given[guid])
            elif a and a.kind == "local project":
                self._sources[guid] = _local_source(a)
            elif guid in self.downloaded:
                self._sources[guid] = _downloaded_source(self.downloaded[guid])
            else:
                self._sources[guid] = None
        return self._sources[guid]

    def add_folder(self, mod: addon.Mod) -> None:
        """A mod folder given by path wins over every other copy; the mod folders next to it (its dependencies,
        downloaded with it) are used for what this machine does not have."""
        self.given[mod.guid] = mod
        for d in sorted(mod.folder.parent.iterdir()):
            other = addon._read_mod(d, "folder") if d.is_dir() and d != mod.folder else None
            if other and other.guid and other.guid not in self.given and other.guid not in self.downloaded \
                    and other.guid not in self.addons:
                self.given[other.guid] = other

    def add_project(self, folder: Path) -> str | None:
        """A local project given by the path of its folder (a .gproj, no .pak): read from its files, it wins
        over every other copy. None when the folder is not one."""
        if any(folder.glob("*.pak")):
            return None
        gproj = next(iter(sorted(folder.glob("*.gproj"))), None)
        a = read_gproj(gproj) if gproj else None
        if a is None:
            return None
        if not a.guid:
            raise ToolError(f"{folder}: no GUID in its .gproj.")
        a.kind = "local project"
        self.addons[a.guid] = a
        self.given.pop(a.guid, None)
        self._sources.pop(a.guid, None)
        return a.guid

    def resolve(self, ref: str) -> str:
        """GUID of a mod named by GUID, gproj ID, Workshop name, project title, folder name or folder path."""
        p = Path(ref.strip().strip('"'))
        if p.is_absolute() and p.is_dir():
            guid = self.add_project(p)
            if guid:
                return guid
        folder = addon.mod_folder(ref)
        if folder:
            if not folder.guid:
                raise ToolError(f"{folder.folder}: no GUID in its .gproj.")
            self.add_folder(folder)
            return folder.guid
        m = GUID.match(ref.strip())
        if m:
            return m.group(1).upper()
        r = ref.strip().lower()
        hits = {g for g, a in self.addons.items() if a.kind != "base game"
                and r in (a.id.lower(), a.title.lower(), a.path.parent.name.lower())}
        hits |= {g for g, d in self.downloaded.items() if r in (d.name.lower(), d.id.lower(), d.folder.name.lower())}
        if len(hits) == 1:
            return hits.pop()
        if hits:
            raise ToolError(f'"{ref}" names several mods: {", ".join(sorted(hits))}. Use the GUID.')
        raise ToolError(f'No mod named "{ref}" on this machine (local projects and downloaded mods).')


def resolve_order(top_level: list[str], dependencies: Callable[[str], tuple[str, ...]],
                  ignored: set[str]) -> tuple[list[str], dict[str, str]]:
    """Load order of a mod list: the list order, each mod preceded by its dependencies not loaded yet.
    Returns (GUIDs in load order, {GUID: list entry that brings it})."""
    order: list[str] = []
    brought_by: dict[str, str] = {}
    seen: set[str] = set()

    def add(guid: str, root: str) -> None:
        if guid in seen or guid in ignored:
            return
        seen.add(guid)
        for dep in dependencies(guid):
            add(dep, root)
        order.append(guid)
        brought_by[guid] = root

    for guid in top_level:
        add(guid, guid)
    return order, brought_by


# ── Reading scripts and merged files ─────────────────────────────────────────

def block_end(text: str, start: int) -> int:
    """Index just after the brace block opened before start."""
    depth, i = 1, start
    while i < len(text) and depth:
        c = text[i]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
        elif c == '"':
            i = text.find('"', i + 1)
            if i == -1:
                return len(text)
        i += 1
    return i


def method_overrides(source: Source) -> list[tuple[str, str, bool, str]]:
    """[(class, method, calls super, script)] for every override inside a modded class of the mod."""
    found = []
    for key, (path, _) in source.files().items():
        if not key.endswith(".c"):
            continue
        text = COMMENTS.sub("", source.text(key))
        for cls in MODDED_CLASS.finditer(text):
            body = text[cls.end():block_end(text, cls.end())]
            for method in METHOD.finditer(body):
                inner = body[method.end():block_end(body, method.end())]
                found.append((cls.group(1), method.group(1), f"super.{method.group(1)}" in inner, path))
    return found


def block_key(header: str) -> tuple[str, bool]:
    """Key of a block header, and whether objects under it can be matched between mods.

    'SCR_X "{GUID}" : "{...}parent.et"' -> 'SCR_X "{GUID}"' (matched by its id); 'm_aActions' or
    'components' (a member) is matched by name. 'SCR_X' alone, an object without id in a list, cannot be
    matched: two mods adding such objects add different objects, so their properties are not compared."""
    header = header.split(" : ")[0].strip()
    if not header:
        return "{", True
    if '"' in header or " " in header:
        return header, True
    return header, not header[0].isupper()


def property_values(text: str) -> dict[tuple[str, ...], str]:
    """{(object path..., property): value} of a merged-format file, for the objects that can be matched."""
    values: dict[tuple[str, ...], str] = {}
    stack: list[tuple[str, bool]] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("//"):
            continue
        if line == "}":
            if stack:
                stack.pop()
            continue
        if line.endswith("{"):
            stack.append(block_key(line[:-1]))
            continue
        matchable = all(ok for _, ok in stack[1:])  # the root object is always the file's own
        if "{" in line and line.endswith("}"):  # one-line block: 'header { values }'
            header, _, inner = line[:-1].partition("{")
            key, ok = block_key(header)
            if matchable and ok:
                values[tuple(k for k, _ in stack) + (key,)] = inner.strip()
            continue
        name, _, value = line.partition(" ")
        if matchable:
            values[tuple(k for k, _ in stack) + (name,)] = value.strip()
    return values


# ── Analysis ─────────────────────────────────────────────────────────────────

@dataclass
class Result:
    methods: list[dict]
    files: list[dict]


def find_conflicts(sources: list[Source], order: list[str], families: dict[str, list[str]] | None = None,
                   depends_on: Callable[[str, str], bool] | None = None) -> Result:
    rank = {g: i for i, g in enumerate(order)}
    by_guid = {s.guid: s for s in sources}
    families = families or {}

    def family(guid: str) -> str:
        name = by_guid[guid].name
        return next((f for f, prefixes in families.items() if any(name.startswith(p) for p in prefixes)), guid)

    def one_family(guids) -> bool:
        return len({family(g) for g in guids}) < 2

    def ranked(guids: list[str]) -> list[str]:
        return sorted((g for g in guids if g in rank), key=rank.get) + [g for g in guids if g not in rank]

    overrides: dict[tuple[str, str], dict[str, tuple[bool, str]]] = defaultdict(dict)
    for s in sources:
        for cls, method, calls_super, path in method_overrides(s):
            cur = overrides[(cls, method)].get(s.guid)
            # Several overrides of one method in one mod: it breaks the chain if any of them does
            if cur is None or (cur[0] and not calls_super):
                overrides[(cls, method)][s.guid] = (calls_super, path)
    methods = []
    for (cls, method), per_mod in sorted(overrides.items()):
        if len(per_mod) < 2 or all(c for c, _ in per_mod.values()) or one_family(per_mod):
            continue
        chain = list(reversed(ranked(list(per_mod))))  # the first to run first
        dead, stopped_by = [], None
        for g in chain:
            if stopped_by:
                dead.append(g)
            elif not per_mod[g][0]:
                stopped_by = g
        skippers = [g for g in per_mod if not per_mod[g][0]]
        others = [g for g in per_mod if g != skippers[0]]
        if len(skippers) == 1 and depends_on and any(depends_on(skippers[0], g) for g in others):
            advice = ("patch", skippers[0], [g for g in others if depends_on(skippers[0], g)])
        elif len(skippers) == 1:
            advice = ("first", skippers[0], others)
        else:
            advice = ("none", None, skippers)
        methods.append({"class": cls, "method": method, "chain": chain, "per_mod": per_mod,
                        "stopped_by": stopped_by, "dead": dead, "advice": advice})

    owners: dict[str, list[str]] = defaultdict(list)
    for s in sources:
        for key in s.files():
            if "/" in key and not key.endswith(SKIPPED_EXTENSIONS):  # root files are project files
                owners[key].append(s.guid)
    files = []
    for key, guids in sorted(owners.items()):
        if len(guids) < 2 or one_family(guids):
            continue
        contents = {g: by_guid[g].files()[key][1]() for g in guids}
        if len(set(contents.values())) == 1:
            continue  # identical copies
        guids = ranked(guids)
        path = by_guid[guids[-1]].files()[key][0]
        if key.endswith(MERGED_EXTENSIONS):
            per = {g: property_values(contents[g].decode("utf-8-sig", "replace")) for g in guids}
            clashes = []
            for prop in sorted({k for values in per.values() for k in values}):
                if len(prop) == 2 and prop[1] == "ID":
                    continue  # the root object's ID is the file's own identity
                setters = [(g, per[g][prop]) for g in guids if prop in per[g]]
                if len({v for _, v in setters}) > 1 and not one_family([g for g, _ in setters]):
                    clashes.append((" / ".join(prop), setters))
            if clashes:
                files.append({"path": path, "kind": "same property", "mods": guids, "clashes": clashes})
        else:
            files.append({"path": path, "kind": "replaced whole", "mods": guids})
    return Result(methods, group_replaced(files))


def group_replaced(files: list[dict], minimum: int = 3) -> list[dict]:
    """Files replaced whole by the same mods in the same folder become one entry listing them."""
    groups: dict[tuple, list[dict]] = defaultdict(list)
    for item in files:
        if item["kind"] == "replaced whole":
            groups[(item["path"].rsplit("/", 1)[0], tuple(item["mods"]))].append(item)
    out, done = [], set()
    for item in files:
        if item["kind"] != "replaced whole":
            out.append(item)
            continue
        key = (item["path"].rsplit("/", 1)[0], tuple(item["mods"]))
        group = groups[key]
        if len(group) < minimum:
            out.append(item)
        elif key not in done:
            done.add(key)
            out.append({"path": key[0] + "/", "kind": "replaced whole", "mods": list(key[1]),
                        "names": [g["path"].rsplit("/", 1)[1] for g in group]})
    return out


# ── Tool ─────────────────────────────────────────────────────────────────────

def _server_mods(path: str) -> list[tuple[str, str]]:
    p = Path(path)
    if not p.is_file():
        raise ToolError(f"Server config not found: {path}")
    try:
        data = json.loads(p.read_text(encoding="utf-8-sig"))
    except ValueError as e:
        raise ToolError(f"{path} is not valid JSON: {e}") from e
    mods = data.get("mods") if "mods" in data else (data.get("game") or {}).get("mods")
    if not isinstance(mods, list):
        raise ToolError(f"{path}: no game.mods list (nor a top-level mods list).")
    return [(str(m.get("modId", "")).upper(), m.get("name", "")) for m in mods if isinstance(m, dict)]


def conflicts(mods: list[str] | None = None, server_config: str | None = None,
              families: dict[str, list[str]] | None = None, profile: Profile = "any", limit: int = 30) -> str:
    if not mods and not server_config:
        raise ToolError("Give mods (in list order), a server_config, or both (mods are then added at the end of its list).")
    cat = Catalog(profile)
    top: list[str] = []
    listed_names: dict[str, str] = {}
    origin = "the given list"
    if server_config:
        entries = _server_mods(server_config)
        top = [g for g, _ in entries]
        listed_names = {g: n for g, n in entries}
        origin = f"server config {server_config}" + (" + the given mods (at the end, or in their place when listed)" if mods else "")
    # A given mod already in the server list keeps its place there (its given copy is the one read)
    top += [g for g in (cat.resolve(r) for r in mods or []) if g not in top]

    missing: dict[str, set[str]] = defaultdict(set)  # GUID -> who needs it

    def dependencies(guid: str) -> tuple[str, ...]:
        s = cat.source(guid)
        return s.dependencies if s else ()

    order, brought_by = resolve_order(top, dependencies, cat.base)
    sources = []
    for g in order:
        s = cat.source(g)
        if s:
            sources.append(s)
        else:
            missing[g].add(listed_names.get(g) or "")
    names = {s.guid: s.name for s in sources}
    for s in sources:
        for d in s.dependencies:
            if d in missing:
                missing[d].add(f"needed by {s.name}")

    closure_cache: dict[str, set[str]] = {}

    def closure(guid: str) -> set[str]:
        if guid not in closure_cache:
            closure_cache[guid] = set(resolve_order([guid], dependencies, cat.base)[0]) - {guid}
        return closure_cache[guid]

    result = find_conflicts(sources, order, families, depends_on=lambda a, b: b in closure(a))
    name = lambda g: names.get(g, g)  # noqa: E731

    lines = [f"Load order: {len(sources)} mods, from {origin} (each mod after its dependencies):"]
    lines += [f"  {i + 1:>2}. {s.label}" + (f"  (brought by {name(brought_by[s.guid])})"
                                             if brought_by.get(s.guid) not in (s.guid, None) else "")
              for i, s in enumerate(sources)]
    if missing:
        lines.append("Not found on this machine (left out): " + "; ".join(
            f"{g}" + (f" ({', '.join(sorted(w for w in who if w))})" if any(who) else "") for g, who in missing.items()))
    if families:
        lines.append("Families (conflicts inside one family are not reported): "
                     + "; ".join(f"{f}: {', '.join(p)}" for f, p in families.items()))

    lines += ["", f"Method conflicts (an override without super): {len(result.methods)}"]
    for item in result.methods[:limit]:
        per = item["per_mod"]
        chain = " -> ".join(f"{name(g)}{'' if per[g][0] else ' [no super]'}" for g in item["chain"])
        lines.append(f"  {item['class']}.{item['method']}: {chain}")
        lines.append("    never run: " + (", ".join(name(g) for g in item["dead"]) if item["dead"] else "none"))
        kind, who, others = item["advice"]
        if kind == "first":
            ok = all(order.index(who) < order.index(g) for g in others)
            via = f" (brought by {name(brought_by[who])})" if brought_by.get(who) != who else ""
            lines.append(f"    to keep every override: load {name(who)}{via} before {', '.join(name(g) for g in others)}"
                         f" — {'already the case' if ok else 'NOT the case'}")
        elif kind == "patch":
            lines.append(f"    {name(who)} depends on {', '.join(name(g) for g in others)} and replaces it on purpose: "
                         "no load order changes it")
        else:
            lines.append(f"    no load order keeps them all ({', '.join(name(g) for g in others)} skip super): "
                         "choose one, or write a compatibility patch")
        lines += [f"    {name(g)}: {per[g][1]}" for g in item["chain"]]
    if len(result.methods) > limit:
        lines.append(f"  ... and {len(result.methods) - limit} more")

    lines += ["", f"File conflicts: {len(result.files)} (the last loaded mod wins)"]
    for item in result.files[:limit]:
        mods_txt = " < ".join(name(g) for g in item["mods"])
        if item["kind"] == "same property":
            lines.append(f"  {item['path']} — same property set differently ({len(item['clashes'])}): {mods_txt}")
            for prop, setters in item["clashes"][:5]:
                lines.append(f"    {prop}: " + "; ".join(f"{name(g)} = {v[:80]}" for g, v in setters))
            if len(item["clashes"]) > 5:
                lines.append(f"    ... and {len(item['clashes']) - 5} more")
        elif "names" in item:
            shown = ", ".join(item["names"][:8]) + (f" (+{len(item['names']) - 8})" if len(item["names"]) > 8 else "")
            lines.append(f"  {item['path']} — {len(item['names'])} files replaced whole: {mods_txt}: {shown}")
        else:
            lines.append(f"  {item['path']} — replaced whole: {mods_txt}")
    if len(result.files) > limit:
        lines.append(f"  ... and {len(result.files) - limit} more")
    lines += ["", "Read as text: a conditional super call counts as a call; the effect of a conflict in game is to "
                  "judge by reading both versions (addon_read, project_read)."]
    return "\n".join(lines)


def register(server: MCPServer) -> None:
    @server.tool(annotations=READ_ONLY)
    def mod_conflicts(
        mods: Annotated[list[str] | None, Field(description="Mods in list order (a server's mod list order): GUID, gproj ID, Workshop name, local project title, the absolute path of a mod folder downloaded outside the profiles (the mod folders next to it are used for its dependencies), or the absolute path of a local project folder (a .gproj, no .pak; read from its files). Their dependencies are added before each, as the game does.")] = None,
        server_config: Annotated[str | None, Field(description="Path of a dedicated server config (game.mods) or of a bare {\"mods\": [...]} list. With mods too, they are added at the end of its list (a candidate mod); one already in the list keeps its place.")] = None,
        families: Annotated[dict[str, list[str]] | None, Field(description="Mods made to work together, as {family: [name prefixes]}, e.g. {\"ACE\": [\"ACE \"], \"RHS\": [\"RHS - \"]}: conflicts inside one family are not reported.")] = None,
        profile: Annotated[Profile, Field(description="Which downloaded copy to read: any = the newest, workbench or game = that profile. A local project is always read from its folder.")] = "any",
        limit: Annotated[int, Field(ge=1, le=500, description="Maximum conflicts listed per kind.")] = 30,
    ) -> str:
        """Conflicts between the mods of a list, in the order the game loads them.

        Resolves the load order (list order, each mod preceded by its dependencies not
        loaded yet), then reports: the same method overridden in modded classes by several
        mods where one does not call super (which versions never run, and the load order
        that keeps them all when only one skips super); the same property of the same
        object set differently in a prefab, config or layout; files replaced whole by a
        later mod. Local projects are read from their folders, downloaded mods from their
        .pak archives.
        """
        return conflicts(mods, server_config, families, profile, limit)
