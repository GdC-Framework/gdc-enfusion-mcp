"""mod_validate: check a mod project without building it.

Checks (each can be run alone):
- gproj      : the .gproj parses; ID, GUID (16 hex), Dependencies; the base game is reached
               directly or through a dependency; dependencies unknown on this machine.
- scripts    : every .c is in a script module folder (folders read from the .gproj files of the
               base game, the mod and its dependencies, not a fixed list); every parent class
               ("class A : B", "modded class A") exists in the API data, the mod, or the scripts
               of its dependencies (including the data.pak of downloaded mods).
- syntax     : every Enfusion text resource parses (strict).
- references : every "{GUID}path" in text resources points to a resource known to the base game,
               the mod, or its dependencies.
- resources  : duplicate GUIDs, file names with broken encoding, resources without .meta.
- naming     : class name prefixes (informative).
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from enfusion_mcp import config
from enfusion_mcp.formats import enfusion_text, pak, rdb
from enfusion_mcp.game import data
from enfusion_mcp.game.addons import Addon, known_addons, read_gproj
from enfusion_mcp.tools import api
from enfusion_mcp.tools.project import Project, _metas, project_dir, walk_files

READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=False)
CHECKS = ("gproj", "scripts", "syntax", "references", "resources", "naming")
BASE_GAME = "58D0FB3206B6F859"
TEXT_EXTS = {".et", ".ct", ".conf", ".layer", ".ent", ".layout", ".emat", ".st", ".styles", ".imageset", ".gproj"}
REF_EXTS = TEXT_EXTS - {".gproj"}
# Registered resources that normally have a .meta (sources like .fbx/.png/.tif may too, not required).
# Scripts (.c) and layers (.layer) normally have no .meta (checked on 655 files of local projects).
NEEDS_META = {".et", ".ct", ".conf", ".ent", ".layout", ".emat", ".st", ".edds", ".xob", ".imageset",
              ".styles", ".ptc", ".acp", ".sig", ".anm", ".asi", ".agr", ".agf", ".aw", ".txa", ".nmn", ".topo"}
# A resource reference is "{GUID}path.ext"; a bare "{GUID}" is an object id (component, item, point...).
REF = re.compile(r"\{([0-9A-Fa-f]{16})\}([^\"\s{}]+\.\w+)")
CLASS = re.compile(r"\b(modded\s+)?(?:sealed\s+)?class\s+(\w+)\s*(?:<[^>{]*>)?\s*(?::\s*(?:extends\s+)?(\w+))?")
COMMENTS = re.compile(r"//[^\n]*|/\*.*?\*/", re.S)
MOJIBAKE = re.compile("[ÃÂ][\u0080-¿]")


@dataclass
class Report:
    issues: dict[str, list[tuple[str, str]]] = field(default_factory=lambda: defaultdict(list))  # check -> (level, msg)

    def add(self, check: str, level: str, msg: str) -> None:
        self.issues[check].append((level, msg))


def _rel(p: Path, root: Path) -> str:
    return p.relative_to(root).as_posix()


def _files(root: Path):
    return walk_files(root)


def dependency_closure(gproj_addon: Addon, addons: dict[str, Addon]) -> tuple[list[Addon], list[str]]:
    """Dependencies (transitive) known on this machine, and the unknown GUIDs."""
    seen, known, unknown, todo = set(), [], [], list(gproj_addon.dependencies)
    while todo:
        g = todo.pop(0)
        if not g or g in seen:  # an empty value is reported by the gproj check
            continue
        seen.add(g)
        a = addons.get(g)
        if a is None:
            unknown.append(g)
            continue
        known.append(a)
        todo.extend(a.dependencies)
    return known, unknown


def module_folders(gprojs: list[Path]) -> set[str]:
    """Lower-case script folder paths of all ScriptModulePathClass blocks of these .gproj files."""
    out: set[str] = set()
    for g in gprojs:
        try:
            root = enfusion_text.parse(g.read_text(encoding="utf-8", errors="replace"), strict=False)
        except (OSError, enfusion_text.EnfusionSyntaxError):
            continue
        for n in root.walk():
            if n.header[:1] == ["ScriptModulePathClass"]:
                paths = n.child("Paths")
                for v in paths.values if paths else []:
                    out.add(re.sub(r"^\{[0-9A-Fa-f]{16}\}", "", v).strip("/").lower())
    return out


def classes_in(text: str) -> list[tuple[bool, str, str | None]]:
    return [(bool(m.group(1)), m.group(2), m.group(3)) for m in CLASS.finditer(COMMENTS.sub("", text))]


def addon_resources_and_classes(a: Addon) -> tuple[dict[str, str], set[str], list[Path]]:
    """GUID -> path, class names and .gproj of one dependency (downloaded: rdb + data.pak; local: files)."""
    folder = a.path.parent
    guids: dict[str, str] = {}
    classes: set[str] = set()
    if (folder / "resourceDatabase.rdb").is_file():
        try:
            for e in rdb.parse((folder / "resourceDatabase.rdb").read_bytes()).entries:
                if e.guid:
                    guids[e.guid] = e.path
        except rdb.RdbFormatError:
            pass
    paks = sorted(folder.glob("*.pak"))
    for p in paks:
        try:
            for entry in pak.read_index(p):
                if entry.path.lower().endswith(".c"):
                    classes.update(c for _, c, _ in classes_in(pak.read_file(entry).decode("utf-8", "replace")))
        except (OSError, pak.PakFormatError):
            pass
    if not paks:  # a local project: loose files
        for meta in _metas(folder):
            m = re.search(r'Name\s+"\{([0-9A-Fa-f]{16})\}', meta.read_text(encoding="utf-8", errors="replace"))
            if m:
                guids.setdefault(m.group(1).upper(), _rel(meta.with_suffix(""), folder))
        for c in folder.rglob("*.c"):
            classes.update(n for _, n, _ in classes_in(c.read_text(encoding="utf-8", errors="replace")))
    return guids, classes, [a.path]


def validate(project: str, checks: list[str] | None = None) -> str:
    root = project_dir(project).resolve()
    gprojs = sorted(root.glob("*.gproj"))
    run = set(checks or CHECKS)
    rep = Report()
    if not gprojs:
        raise ToolError(f"No .gproj in {root}.")
    if len(gprojs) > 1:
        rep.add("gproj", "warning", f"Several .gproj files: {', '.join(g.name for g in gprojs)}")
    gproj = gprojs[0]
    me = read_gproj(gproj)
    addons = known_addons()
    deps, unknown = dependency_closure(me, addons) if me else ([], [])
    files = list(_files(root))

    if "gproj" in run:
        try:
            gp = enfusion_text.parse(gproj.read_text(encoding="utf-8", errors="replace")).child("GameProject")
        except enfusion_text.EnfusionSyntaxError as e:
            gp = None
            rep.add("gproj", "error", f"{gproj.name}: {e}")
        if gp is None:
            rep.add("gproj", "error", f"{gproj.name}: no GameProject block")
        else:
            if not gp.get("ID"):
                rep.add("gproj", "error", "missing ID")
            guid = gp.get("GUID") or ""
            if not re.fullmatch(r"[0-9A-Fa-f]{16}", guid):
                rep.add("gproj", "error", f"GUID '{guid}' is not 16 hexadecimal characters")
            if not gp.child("Dependencies"):
                rep.add("gproj", "error", "no Dependencies block: the mod depends on nothing, not even the base game")
            elif "" in gp.child("Dependencies").values:
                rep.add("gproj", "warning", 'Dependencies holds an empty value ("")')
            elif BASE_GAME not in {a.guid for a in deps}:
                rep.add("gproj", "error", f"the base game ({BASE_GAME}) is not reached, directly or through a dependency")
            for g in unknown:
                rep.add("gproj", "warning", f"dependency {g} is unknown on this machine (not downloaded?): "
                                            "its resources and classes cannot be checked")

    dep_guids: dict[str, str] = {}
    dep_classes: set[str] = set()
    dep_gprojs: list[Path] = []
    if run & {"scripts", "references"}:
        for a in deps:
            if a.kind == "base game":
                dep_gprojs.append(a.path)
                continue
            g2, c2, gp2 = addon_resources_and_classes(a)
            dep_guids.update(g2)
            dep_classes |= c2
            dep_gprojs += gp2

    scripts = [f for f in files if f.suffix.lower() == ".c"]
    own_classes: dict[str, str] = {}
    script_decls = []
    for f in scripts:
        text = f.read_text(encoding="utf-8", errors="replace")
        for modded, name, parent in classes_in(text):
            script_decls.append((f, modded, name, parent))
            if not modded:
                own_classes.setdefault(name, _rel(f, root))

    if "scripts" in run:
        folders = module_folders(dep_gprojs + [gproj])
        for f in scripts:
            rel = _rel(f, root).lower()
            if not any(rel.startswith(d + "/") for d in folders):
                rep.add("scripts", "error", f"{_rel(f, root)}: not in a script module folder "
                                            f"({', '.join(sorted(folders))}): it is not compiled")
        idx = api.load(str(config.data_dir()))
        known = lambda c: c.lower() in idx.by_name or c in own_classes or c in dep_classes
        for f, modded, name, parent in script_decls:
            if modded and not known(name) and name not in own_classes:
                rep.add("scripts", "warning", f"{_rel(f, root)}: 'modded class {name}': no class {name} in the API "
                                              "data, the mod or its dependencies")
            if parent and not known(parent):
                rep.add("scripts", "warning", f"{_rel(f, root)}: class {name} extends {parent}, unknown to the API "
                                              "data, the mod and its dependencies")

    if "syntax" in run:
        for f in files:
            if f.suffix.lower() in TEXT_EXTS | {".meta"}:
                raw = f.read_bytes()
                if b"\x00" in raw[:4096]:
                    continue
                try:
                    text = raw.decode("utf-8", "replace")
                    # Big layers: structural check only (building the tree would cost time and memory).
                    enfusion_text.check_syntax(text) if len(raw) > 1_000_000 else enfusion_text.parse(text)
                except enfusion_text.EnfusionSyntaxError as e:
                    rep.add("syntax", "error", f"{_rel(f, root)}: {e}")

    own: dict[str, list[str]] = defaultdict(list)
    for meta in _metas(root):
        m = re.search(r'Name\s+"\{([0-9A-Fa-f]{16})\}', meta.read_text(encoding="utf-8", errors="replace"))
        if m:
            own[m.group(1).upper()].append(_rel(meta.with_suffix(""), root))

    if "references" in run:
        game = data.get(str(config.game_path()))
        broken: dict[str, list[str]] = defaultdict(list)
        moved = 0
        for f in files:
            if f.suffix.lower() not in REF_EXTS:
                continue
            text = f.read_text(encoding="utf-8", errors="replace")
            for m in REF.finditer(text):
                g, path = m.group(1).upper(), m.group(2)
                target = own.get(g, [None])[0] or dep_guids.get(g) or game.path_by_guid.get(g)
                if target is None:
                    broken[f"{{{g}}}{path}"].append(f"{_rel(f, root)}:{text.count(chr(10), 0, m.start()) + 1}")
                elif target.lower() != path.lower():
                    moved += 1
        by_path = {p.lower(): g for g, paths in own.items() for p in paths}
        for ref, where in sorted(broken.items()):
            more = f" (+{len(where) - 3} more)" if len(where) > 3 else ""
            other = by_path.get(ref[18:].lower())
            why = (f"a file exists at that path but its GUID is {{{other}}}: the reference has an outdated GUID"
                   if other else "no such resource in the base game, the mod or its dependencies")
            rep.add("references", "error", f"{ref}: {why}; used in {', '.join(where[:3])}{more}")
        if moved:
            rep.add("references", "info", f"{moved} references give an outdated path after a valid GUID "
                                          "(they still work: Enfusion resolves the GUID)")

    if "resources" in run:
        for g, paths in own.items():
            if len(paths) > 1:
                rep.add("resources", "error", f"GUID {g} is used by several files: {', '.join(paths)}")
        for f in files:
            if MOJIBAKE.search(f.name) and not f.name.endswith(".meta"):
                rep.add("resources", "warning", f"{_rel(f, root)}: file name with broken encoding (e.g. 'Ã©' for 'é')")
        missing = [f for f in files if f.suffix.lower() in NEEDS_META and not f.with_name(f.name + ".meta").is_file()]
        if missing:
            sample = ", ".join(_rel(f, root) for f in missing[:5])
            rep.add("resources", "info", f"{len(missing)} resources have no .meta (not registered yet): {sample}"
                                         + (" ..." if len(missing) > 5 else ""))

    if "naming" in run:
        prefixes = Counter(m.group(1) for _, modded, name, _ in script_decls if not modded
                           for m in [re.match(r"^([A-Za-z0-9]+)_", name)] if m)
        if len(prefixes) > 1:
            main, _ = prefixes.most_common(1)[0]
            for p, n in prefixes.items():
                if p != main:
                    rep.add("naming", "info", f"{n} class(es) use the prefix {p}_ instead of the main prefix {main}_")

    order = {"error": 0, "warning": 1, "info": 2}
    totals = Counter(level for issues in rep.issues.values() for level, _ in issues)
    lines = [f"Validated {root} ({len(files)} files, {len(scripts)} scripts, {len(deps)} known dependencies): "
             f"{totals['error']} errors, {totals['warning']} warnings, {totals['info']} notes."]
    for check in CHECKS:
        if check not in run:
            continue
        issues = sorted(rep.issues.get(check, []), key=lambda x: order[x[0]])
        lines.append(f"\n[{check}] " + ("OK" if not issues else f"{len(issues)} item(s)"))
        for level, msg in issues[:40]:
            lines.append(f"  {level.upper():7} {msg}")
        if len(issues) > 40:
            lines.append(f"  ... and {len(issues) - 40} more")
    return "\n".join(lines)


def register(server: MCPServer) -> None:
    @server.tool(annotations=READ_ONLY)
    def mod_validate(
        project: Project,
        checks: Annotated[list[Literal[CHECKS]] | None, Field(  # type: ignore[valid-type]
            description="Checks to run (default: all): gproj, scripts, syntax, references, resources, naming.")] = None,
    ) -> str:
        """Check a mod project without building it: .gproj identity and dependencies; script folders and
        parent classes (against the API data, the mod and its dependencies, including the .pak of downloaded
        mods); syntax of every text resource; every {GUID}path reference resolves; duplicate GUIDs, file names
        with broken encoding, files without .meta; class prefixes. Read-only."""
        return validate(project, checks)
