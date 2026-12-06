"""Versions of a downloaded mod, and what a local project relies on in it.

addon_snapshot keeps a copy of a downloaded mod before an update replaces it, outside the mods:
<ENFUSION_SNAPSHOT_DIR or %LOCALAPPDATA%/gdc-enfusion-mcp/snapshots>/<GUID>/<version>/
    manifest.json   name, ID, version, profile, date, dependencies, every file of the .pak
                    archives (size, compressed size, kept or not) and the GUIDs of resourceDatabase.rdb
    files/<path>    the text files (scripts, prefabs, configs, layers, layouts...)
Binary files (textures, models, sounds) are not kept: addon_diff compares their sizes only.

addon_diff compares two versions of one mod: its Workbench and game copies (each profile downloads
separately, so they are often at different versions) or a snapshot.

addon_exposure lists what a local project relies on in a downloaded mod: the classes it modifies or
inherits that the mod declares or modifies, the files of the mod it replaces, the resources of the
mod it references.
"""

from __future__ import annotations

import difflib
import json
import re
import shutil
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Annotated, Callable

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from gdc_enfusion_mcp import config
from gdc_enfusion_mcp.formats import pak
from gdc_enfusion_mcp.game.addons import dependency_closure, known_addons, read_gproj
from gdc_enfusion_mcp.game.data import normalize
from gdc_enfusion_mcp.tools import addon
from gdc_enfusion_mcp.tools.addon import ModRef, ProfileArg, Profile
from gdc_enfusion_mcp.tools.game import _ext, _format_size
from gdc_enfusion_mcp.tools.project import Project, project_dir, walk_files
from gdc_enfusion_mcp.tools.validate import REF, REF_EXTS, TEXT_EXTS as VALIDATE_TEXT_EXTS, classes_in

READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=False)
# Writes only under the snapshot folder, never in a mod; an existing snapshot is not rewritten.
KEEPS = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=True, open_world_hint=False)

# Kept by extension when the content has no null byte (compiled worlds are binary despite .ent).
TEXT_EXTS = VALIDATE_TEXT_EXTS | {".c", ".bt", ".json", ".txt", ".xml", ".csv", ".sounds"}
# Never read: known binary formats, often large.
BINARY_EXTS = {".edds", ".dds", ".xob", ".png", ".tga", ".jpg", ".jpeg", ".wav", ".ogg", ".wem", ".anm",
               ".ttile", ".terr", ".nmn", ".fnt", ".pak", ".bin", ".rdb"}
SNIFF_MAX = 256 * 1024  # other extensions: kept if this small and textual
KEEP_MAX = 16 * 1024 * 1024
MAX_DIFF_LINES = 1500
MANIFEST = "manifest.json"
SNAPSHOT_FORMAT = 1


def _is_text(raw: bytes) -> bool:
    return b"\x00" not in raw[:8192]


def _candidate(path: str, size: int) -> bool:
    ext = _ext(path)
    if ext in BINARY_EXTS:
        return False
    return size <= (KEEP_MAX if ext in TEXT_EXTS else SNIFF_MAX)


def _safe_rel(path: str) -> bool:
    """A path from an archive that can be written under a folder (archives come from the Internet)."""
    parts = path.split("/")
    return bool(path) and not path.startswith("/") and ":" not in path and ".." not in parts and "" not in parts


def _dependencies(folder: Path) -> tuple[str, ...]:
    gproj = next(iter(sorted(folder.glob("*.gproj"))), None)
    a = read_gproj(gproj) if gproj else None
    return a.dependencies if a else ()


# ── One version of a mod: a downloaded copy or a snapshot ───────────────────

@dataclass
class Version:
    label: str
    version: str
    guid: str
    name: str
    files: dict[str, tuple[str, int, int]]  # normalized path -> (path, size, compressed size)
    guids: dict[str, str]  # normalized path -> GUID
    dependencies: tuple[str, ...]
    reader: Callable[[str], bytes | None]  # normalized path -> text content, None for a binary file

    def text(self, key: str) -> bytes | None:
        return self.reader(key) if key in self.files else None


def from_mod(mod: addon.Mod) -> Version:
    mf = addon.files_of(mod)

    def reader(key: str) -> bytes | None:
        e = mf.files[key]
        if not _candidate(e.path, e.size):
            return None
        raw = pak.read_file(e)
        return raw if _is_text(raw) else None

    return Version(label=f"{mod.version or '(no version)'} [{mod.profile}]", version=mod.version, guid=mod.guid,
                   name=mod.name, files={k: (e.path, e.size, e.compressed_size) for k, e in mf.files.items()},
                   guids={normalize(p): g for p, g in mf.guids.items()}, dependencies=_dependencies(mod.folder),
                   reader=reader)


def _read_manifest(folder: Path) -> dict:
    return json.loads((folder / MANIFEST).read_text(encoding="utf-8"))


def from_snapshot(folder: Path) -> Version:
    m = _read_manifest(folder)
    files, kept = {}, {}
    for path, (size, csize, is_kept) in m["files"].items():
        key = normalize(path)
        files[key] = (path, size, csize)
        if is_kept:
            kept[key] = path

    def reader(key: str) -> bytes | None:
        return (folder / "files" / kept[key]).read_bytes() if key in kept else None

    return Version(label=f"{m['version']} [snapshot of {m['taken'][:10]}]", version=m["version"], guid=m["guid"],
                   name=m["name"], files=files, guids={normalize(p): g for p, g in m["guids"].items()},
                   dependencies=tuple(m.get("dependencies", ())), reader=reader)


# ── Snapshots ────────────────────────────────────────────────────────────────

def _version_folder(version: str) -> str:
    return re.sub(r"[^\w.\-]", "_", version) or "_"


def snapshots_of(guid: str) -> list[tuple[str, Path, str]]:
    """(version, folder, date taken) of every snapshot of a mod, oldest version first."""
    base = config.snapshot_dir() / guid.upper()
    out = []
    for d in base.iterdir() if base.is_dir() else []:
        if (d / MANIFEST).is_file():
            try:
                m = _read_manifest(d)
            except (OSError, ValueError, KeyError):
                continue
            out.append((m["version"], d, m["taken"][:10]))
    return sorted(out, key=lambda s: addon._version_key(s[0]))


def take_snapshot(mod: addon.Mod) -> tuple[Path, bool, int, int, int]:
    """Keep one downloaded copy; return (folder, created, kept files, total files, kept bytes)."""
    if not mod.guid or not mod.version:
        raise ToolError(f"{mod.label}: no GUID or no version in its .gproj / ServerData.json, cannot keep it.")
    dest = config.snapshot_dir() / mod.guid / _version_folder(mod.version)
    if (dest / MANIFEST).is_file():
        m = _read_manifest(dest)
        kept = sum(1 for v in m["files"].values() if v[2])
        return dest, False, kept, len(m["files"]), 0
    tmp = dest.with_name(dest.name + ".partial")
    shutil.rmtree(tmp, ignore_errors=True)
    mf = addon.files_of(mod)
    files, kept_bytes = {}, 0
    for e in mf.files.values():
        keep = False
        if _candidate(e.path, e.size) and _safe_rel(e.path):
            raw = pak.read_file(e)
            if _is_text(raw):
                target = tmp / "files" / e.path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(raw)
                keep, kept_bytes = True, kept_bytes + len(raw)
        files[e.path] = [e.size, e.compressed_size, keep]
    paths = {k: e.path for k, e in mf.files.items()}
    manifest = {
        "format": SNAPSHOT_FORMAT, "guid": mod.guid, "id": mod.id, "name": mod.name, "version": mod.version,
        "profile": mod.profile, "source": str(mod.folder), "taken": datetime.now().isoformat(timespec="seconds"),
        "dependencies": list(_dependencies(mod.folder)), "files": files,
        "guids": {paths.get(normalize(p), p): g for p, g in mf.guids.items()},
    }
    tmp.mkdir(parents=True, exist_ok=True)
    (tmp / MANIFEST).write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.rename(dest)
    return dest, True, sum(1 for v in files.values() if v[2]), len(files), kept_bytes


def _folder_size(folder: Path) -> int:
    return sum(p.stat().st_size for p in folder.rglob("*") if p.is_file()) if folder.is_dir() else 0


def snapshot(mod_ref: str | None = None, project: str | None = None, profile: Profile = "any") -> str:
    if bool(mod_ref) == bool(project):
        raise ToolError("Give either mod or project.")
    mods = addon.all_mods()
    notes: list[str] = []
    folder = addon.mod_folder(mod_ref) if mod_ref else None
    if folder:
        targets = [folder]
    elif mod_ref:
        chosen, others = addon.find_mod(mods, mod_ref, profile)
        targets = [chosen] + (others if profile == "any" else [])
    else:
        root = project_dir(project)
        gproj = next(iter(sorted(root.glob("*.gproj"))), None)
        me = read_gproj(gproj) if gproj else None
        if me is None:
            raise ToolError(f"No readable .gproj in {root}.")
        deps, unknown = dependency_closure(me, known_addons())
        wanted = {a.guid for a in deps if a.kind == "downloaded"}
        targets = [m for m in mods if m.guid in wanted and profile in ("any", m.profile)]
        local = sorted(a.title for a in deps if a.kind == "local project")
        if local:
            notes.append(f"Local projects not kept (their history is theirs): {', '.join(local)}.")
        if unknown:
            notes.append(f"Dependencies not found on this machine: {', '.join(unknown)}.")
        missing = wanted - {m.guid for m in targets}
        if missing:
            notes.append(f"Not downloaded in the {profile} profile: {', '.join(sorted(missing))}.")
    seen: set[tuple[str, str]] = set()
    lines = [f"Snapshot folder: {config.snapshot_dir()}", ""]
    for m in sorted(targets, key=lambda m: (m.name.lower(), addon._version_key(m.version))):
        if (m.guid, m.version) in seen:
            continue
        seen.add((m.guid, m.version))
        try:
            dest, created, kept, total, size = take_snapshot(m)
        except ToolError as e:
            lines.append(f"  skipped  {e}")
            continue
        where = dest.relative_to(config.snapshot_dir()).as_posix()
        if created:
            lines.append(f"  kept     {m.label}: {kept} text files of {total} ({_format_size(size)}) -> {where}")
        else:
            lines.append(f"  already  {m.name} {m.version}: kept earlier ({kept} text files of {total}) in {where}")
    others = []
    for guid in sorted({m.guid for m in targets if m.guid}):
        name = next(m.name for m in targets if m.guid == guid)
        current = {m.version for m in targets if m.guid == guid}
        older = [f"{v} ({d})" for v, _, d in snapshots_of(guid) if v not in current]
        if older:
            others.append(f"  {name}: {', '.join(older)}")
    if others:
        lines += ["", "Other snapshots of these mods:"] + others
    lines += [""] + notes + [f"Snapshot folder size: {_format_size(_folder_size(config.snapshot_dir()))}. "
                             "Delete a <GUID>/<version> folder to free space."]
    return "\n".join(lines).strip()


# ── Choosing the two versions to compare ─────────────────────────────────────

def _versions(mod_ref: str, old: str | None, new: str | None) -> tuple[Version, Version]:
    chosen, others = addon.find_mod(addon.all_mods(), mod_ref, "any")
    copies = [chosen] + others
    snaps = snapshots_of(chosen.guid)

    def available() -> str:
        items = [f"{c.version} [{c.profile}]" for c in copies] + [f"{v} [snapshot]" for v, _, _ in snaps]
        return ", ".join(items)

    def pick(spec: str) -> Version:
        s = spec.strip()
        if s.lower() in ("workbench", "game"):
            for c in copies:
                if c.profile == s.lower():
                    return from_mod(c)
            raise ToolError(f"{chosen.name} is not downloaded in the {s.lower()} profile. Available: {available()}.")
        for c in copies:
            if c.version == s:
                return from_mod(c)
        for v, folder, _ in snaps:
            if v == s:
                return from_snapshot(folder)
        raise ToolError(f'No version "{s}" of {chosen.name}. Available: {available()}.')

    new_v = pick(new) if new else from_mod(chosen)
    if old:
        return pick(old), new_v
    key = addon._version_key(new_v.version)
    candidates = [(c.version, lambda c=c: from_mod(c)) for c in copies if c.version != new_v.version]
    candidates += [(v, lambda f=f: from_snapshot(f)) for v, f, _ in snaps
                   if v != new_v.version and v not in {c.version for c in copies}]
    if not candidates:
        raise ToolError(f"Nothing to compare {chosen.name} {new_v.version} with: no other downloaded copy and no "
                        "snapshot at another version. Keep a copy with addon_snapshot before the next update.")
    older = [c for c in candidates if addon._version_key(c[0]) < key]
    best = max(older or candidates, key=lambda c: addon._version_key(c[0]))
    return best[1](), new_v


# ── What a local project relies on ───────────────────────────────────────────

@dataclass
class ProjectIndex:
    root: Path
    name: str
    guid: str
    dependencies: tuple[str, ...]
    uses: dict[str, list[tuple[str, str]]]  # class -> [(file, "modded" | "inherits")]
    refs: dict[str, set[str]]  # GUID -> files referencing it
    ref_paths: dict[str, set[str]]  # normalized path -> files referencing it
    files: dict[str, str]  # normalized path -> path, for the files a project may replace


def project_index(project: str) -> ProjectIndex:
    root = project_dir(project).resolve()
    gproj = next(iter(sorted(root.glob("*.gproj"))), None)
    me = read_gproj(gproj) if gproj else None
    uses: dict[str, list[tuple[str, str]]] = defaultdict(list)
    refs: dict[str, set[str]] = defaultdict(set)
    ref_paths: dict[str, set[str]] = defaultdict(set)
    files: dict[str, str] = {}
    for f in walk_files(root):
        rel = f.relative_to(root).as_posix()
        ext = _ext(f.name)
        if ext not in (".meta", ".gproj") and f.name.lower() != "resourcedatabase.rdb":
            files[normalize(rel)] = rel
        if ext != ".c" and ext not in REF_EXTS:
            continue
        text = f.read_text(encoding="utf-8", errors="replace")
        if ext == ".c":
            for modded, name, parent in classes_in(text):
                if modded:
                    uses[name].append((rel, "modded"))
                elif parent:
                    uses[parent].append((rel, "inherits"))
        for m in REF.finditer(text):
            guid = m.group(1).upper()
            refs[guid].add(rel)
            ref_paths[normalize(m.group(2))].add(rel)
    return ProjectIndex(root=root, name=(me.id if me else root.name), guid=(me.guid if me else ""),
                        dependencies=me.dependencies if me else (), uses=dict(uses), refs=dict(refs),
                        ref_paths=dict(ref_paths), files=files)


def mod_classes(v: Version) -> dict[str, list[tuple[str, bool, str | None]]]:
    """Class name -> [(script, modded, parent)] for every class the version declares or modifies."""
    out: dict[str, list[tuple[str, bool, str | None]]] = defaultdict(list)
    for key, (path, _, _) in v.files.items():
        if key.endswith(".c"):
            raw = v.text(key)
            for modded, name, parent in classes_in(raw.decode("utf-8", "replace")) if raw else []:
                out[name].append((path, modded, parent))
    return dict(out)


def _how(modded: bool, parent: str | None) -> str:
    return "modded" if modded else (f"declares : {parent}" if parent else "declares")


def _files_list(files, limit: int = 3) -> str:
    files = sorted(files)
    return ", ".join(files[:limit]) + (f" (+{len(files) - limit})" if len(files) > limit else "")


def _dependency_state(idx: ProjectIndex, guid: str) -> str:
    if guid in idx.dependencies:
        return "direct dependency of the project"
    if not idx.dependencies:
        return "the project has no dependencies"
    me = read_gproj(next(iter(sorted(idx.root.glob("*.gproj")))))
    deps, _ = dependency_closure(me, known_addons()) if me else ([], [])
    return "indirect dependency of the project" if guid in {a.guid for a in deps} else "NOT a dependency of the project"


def exposure(project: str, mod_ref: str, profile: Profile = "any", limit: int = 50) -> str:
    mod = addon.mod_folder(mod_ref) or addon.find_mod(addon.all_mods(), mod_ref, profile)[0]
    v = from_mod(mod)
    idx = project_index(project)
    classes = mod_classes(v)
    by_guid = {g: k for k, g in v.guids.items()}

    lines = [f"Project: {idx.name} ({idx.root})", f"Mod: {mod.label} — {mod.guid} ({_dependency_state(idx, mod.guid)})", ""]

    shared = sorted(set(idx.uses) & set(classes))
    lines.append(f"Classes the project modifies or inherits that the mod declares or modifies: {len(shared)}")
    for name in shared:
        mine = "; ".join(f"{how} in {f}" for f, how in sorted(set(idx.uses[name])))
        theirs = "; ".join(f"{_how(m, p)} in {f}" for f, m, p in classes[name])
        lines.append(f"  {name}\n    project: {mine}\n    mod:     {theirs}")

    replaced = sorted(idx.files[k] for k in idx.files if k in v.files)
    lines += ["", f"Files of the mod the project replaces (same path; the mod loaded last wins): {len(replaced)}"]
    lines += [f"  {p}" + (" (both override this base game file)" if addon._base_game_has(p) else "")
              for p in replaced[:limit]]
    lines += [f"  ... and {len(replaced) - limit} more"] if len(replaced) > limit else []

    found, other_guid = [], []
    for guid, users in idx.refs.items():
        key = by_guid.get(guid)
        if key is not None:
            path = v.files[key][0] if key in v.files else key
            note = " (overrides the base game)" if addon._base_game_has(path) else ""
            found.append((path.lower(), f"  {{{guid}}}{path}{note} — {len(users)} file(s): {_files_list(users)}"))
    for key, users in idx.ref_paths.items():
        g = v.guids.get(key)
        if key in v.files and g and g not in idx.refs:
            other_guid.append(f"  {v.files[key][0]}: the mod's GUID is {{{g}}}, the project references this path with "
                              f"another GUID — {_files_list(users)}")
    found.sort()
    refs_files = set().union(*(idx.refs[g] for g in idx.refs if g in by_guid)) if found else set()
    lines += ["", f"Resources of the mod referenced by the project: {len(found)}, in {len(refs_files)} file(s)"]
    lines += [line for _, line in found[:limit]] + ([f"  ... and {len(found) - limit} more"] if len(found) > limit else [])
    if other_guid:
        lines += ["", "Same path as a file of the mod, other GUID (the reference points elsewhere, often the base game):"]
        lines += sorted(other_guid)[:limit]
    if not shared and not replaced and not found:
        lines += ["", "The project relies on nothing in this mod directly (no class, file or resource in common)."]
    lines += ["", "Read from the project's files and the mod's archives: what the project uses through another mod "
                  "(a prefab inheriting from this mod's prefab, for example) is not counted."]
    return "\n".join(lines)


# ── Comparing two versions ───────────────────────────────────────────────────

def _by_folder(paths: list[str]) -> list[str]:
    counts: dict[str, int] = defaultdict(int)
    for p in paths:
        counts["/".join(p.split("/")[:2]) if "/" in p else "(root)"] += 1
    return [f"{folder} ({n})" for folder, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0].lower()))]


def _decode(raw: bytes | None) -> str:
    return raw.decode("utf-8-sig", "replace") if raw else ""


def file_diff(old: Version, new: Version, path: str, context: int = 3) -> str:
    key = normalize(path)
    if key not in old.files and key not in new.files:
        raise ToolError(f"{path} is in neither version ({old.label}, {new.label}).")
    display = (new.files.get(key) or old.files[key])[0]
    head = [f"{new.name}: {display}", f"Old: {old.label}", f"New: {new.label}"]
    o, n = old.files.get(key), new.files.get(key)
    ot, nt = old.text(key), new.text(key)
    if (o and ot is None) or (n and nt is None):
        sizes = f"old {o[1] if o else 'absent'} B, new {n[1] if n else 'absent'} B"
        return "\n".join(head + [f"Binary file (or not kept in the snapshot): {sizes}. Content not compared."])
    if ot == nt:
        return "\n".join(head + ["Identical."])
    diff = list(difflib.unified_diff(_decode(ot).splitlines(), _decode(nt).splitlines(),
                                     fromfile=f"old/{display}" if o else "/dev/null",
                                     tofile=f"new/{display}" if n else "/dev/null", lineterm="", n=context))
    if len(diff) > MAX_DIFF_LINES:
        diff = diff[:MAX_DIFF_LINES] + [f"... {len(diff) - MAX_DIFF_LINES} more lines"]
    return "\n".join(head + [""] + diff)


def diff(mod_ref: str, old: str | None = None, new: str | None = None, path: str | None = None,
         project: str | None = None, limit: int = 50) -> str:
    o, n = _versions(mod_ref, old, new)
    if path:
        return file_diff(o, n, path)

    added_t, removed_t, changed_t, added_b, removed_b, changed_b = [], [], [], [], [], []
    same_size = 0
    scripts: dict[str, tuple[bytes | None, bytes | None]] = {}
    for key in sorted(o.files.keys() | n.files.keys()):
        of, nf = o.files.get(key), n.files.get(key)
        if of and not nf:
            ot = o.text(key)
            (removed_t if ot is not None else removed_b).append(of[0])
            if key.endswith(".c"):
                scripts[of[0]] = (ot, None)
        elif nf and not of:
            nt = n.text(key)
            (added_t if nt is not None else added_b).append(nf[0])
            if key.endswith(".c"):
                scripts[nf[0]] = (None, nt)
        else:
            ot, nt = o.text(key), n.text(key)
            if ot is not None and nt is not None:
                if ot != nt:
                    changed_t.append(nf[0])
                    if key.endswith(".c"):
                        scripts[nf[0]] = (ot, nt)
            elif of[1] != nf[1]:
                changed_b.append(nf[0])
            else:
                same_size += 1

    lines = [f"Mod: {n.name} — {n.guid}", f"Old: {o.label}", f"New: {n.label}", ""]
    if not (added_t or removed_t or changed_t or added_b or removed_b or changed_b):
        lines.append("No difference found in the text files, and no binary file added, removed or resized.")

    def section(title: str, paths: list[str]) -> None:
        if not paths:
            return
        lines.append(f"{title}: {len(paths)} — " + ", ".join(_by_folder(paths)[:8]))
        lines.extend(f"  {p}" for p in paths[:limit])
        if len(paths) > limit:
            lines.append(f"  ... and {len(paths) - limit} more")

    section("Text files changed", changed_t)
    section("Text files added", added_t)
    section("Text files removed", removed_t)
    section("Binary files added", added_b)
    section("Binary files removed", removed_b)
    section("Binary files resized", changed_b)
    if same_size:
        lines.append(f"Binary files of the same size: {same_size}, content not compared.")

    class_lines, changed_classes = [], defaultdict(list)
    for script, (ot, nt) in sorted(scripts.items()):
        before = {c: (m, p) for m, c, p in classes_in(_decode(ot))}
        after = {c: (m, p) for m, c, p in classes_in(_decode(nt))}
        for name in sorted(before.keys() | after.keys()):
            state = "added" if name not in before else "removed" if name not in after else "changed"
            m, p = after.get(name) or before[name]
            changed_classes[name].append(script)
            class_lines.append(f"  {name} ({_how(m, p)}) {state} — {script}")
    if class_lines:
        lines += ["", f"Classes in the changed, added or removed scripts: {len(class_lines)}"]
        lines += class_lines[:limit * 2] + ([f"  ... and {len(class_lines) - limit * 2} more"]
                                            if len(class_lines) > limit * 2 else [])

    new_by_guid = {g: k for k, g in n.guids.items()}
    moved, guid_changed = [], []
    for k in o.files.keys() - n.files.keys():
        g = o.guids.get(k)
        if g and g in new_by_guid:
            moved.append(f"  {{{g}}} {o.files[k][0]} -> {n.files[new_by_guid[g]][0]}")
    for k in o.files.keys() & n.files.keys():
        og, ng = o.guids.get(k), n.guids.get(k)
        if og and ng and og != ng:
            guid_changed.append((k, og, ng))
    if moved:
        lines += ["", f"Resources moved, same GUID (references by GUID still work): {len(moved)}"] + sorted(moved)[:limit]
    if guid_changed:
        lines += ["", f"Same path, new GUID (references to the old GUID break): {len(guid_changed)}"]
        lines += [f"  {n.files[k][0]}: {{{og}}} -> {{{ng}}}" for k, og, ng in sorted(guid_changed)[:limit]]

    if set(o.dependencies) != set(n.dependencies):
        names = {a.guid: a.title for a in known_addons().values()}
        label = lambda g: f"{names.get(g, '?')} ({g})"  # noqa: E731
        lines += ["", "Dependencies:"]
        lines += [f"  + {label(g)}" for g in n.dependencies if g not in o.dependencies]
        lines += [f"  - {label(g)}" for g in o.dependencies if g not in n.dependencies]

    if project:
        idx = project_index(project)
        touched = [f"  {name}: project {how} in {f}; changed in {_files_list(changed_classes[name])}"
                   for name in sorted(changed_classes) if name in idx.uses
                   for f, how in sorted(set(idx.uses[name]))]
        broken = []
        for k in o.files.keys() - n.files.keys():
            g = o.guids.get(k)
            if g and g in new_by_guid:
                continue
            users = idx.ref_paths.get(k, set()) | (idx.refs.get(g, set()) if g else set())
            if users:
                broken.append(f"  {o.files[k][0]} — {_files_list(users)}")
        for k, og, _ in guid_changed:
            if og in idx.refs:
                broken.append(f"  {n.files[k][0]} (old GUID {{{og}}}) — {_files_list(idx.refs[og])}")
        overridden = [idx.files[normalize(p)] for p in changed_t + changed_b + removed_t + removed_b
                      if normalize(p) in idx.files]
        lines += ["", f"Project {idx.name}:"]
        lines.append(f"  Classes it modifies or inherits, changed by this update: {len(touched)}")
        lines += ["  " + t for t in touched]
        lines.append(f"  Resources it references that the new version no longer has: {len(broken)}")
        lines += ["  " + b for b in sorted(broken)]
        if broken:
            lines.append("    The Workbench silently drops a missing prefab reference when it saves a world: "
                         "fix these files before saving them.")
        lines.append(f"  Files it replaces that the update changed or removed: {len(overridden)}")
        lines += [f"    {p}" for p in sorted(overridden)]

    lines += ["", "Details of one file: addon_diff with path."]
    return "\n".join(lines)


def register(server: MCPServer) -> None:
    @server.tool(annotations=KEEPS)
    def addon_snapshot(
        mod: Annotated[str | None, Field(description="Downloaded mod to keep: GUID, gproj ID, Workshop name or folder name; or the absolute path of a mod folder downloaded outside the profiles (an old version fetched from the Workshop).")] = None,
        project: Annotated[str | None, Field(description="Instead of mod: keep every downloaded mod this local project depends on, recursively (gproj ID, .gproj path or folder).")] = None,
        profile: Annotated[Profile, Field(description="any = every downloaded copy (Workbench and game profiles, often at different versions); workbench or game = that profile's copy only.")] = "any",
    ) -> str:
        """Keep a copy of a downloaded mod's current version, to compare it later with addon_diff.

        Run it before an update replaces the mod (before syncing the game's mods to the
        Workbench, for example): once replaced, the old version is gone. Keeps the text
        files (scripts, prefabs, configs, layers, layouts...), the list of all files with
        their sizes, the GUIDs and the dependencies, in the snapshot folder outside the
        mods (ENFUSION_SNAPSHOT_DIR, by default %LOCALAPPDATA%/gdc-enfusion-mcp/snapshots).
        A version already kept is not rewritten. Nothing is deleted: the result gives the
        folder size.
        """
        return snapshot(mod, project, profile)

    @server.tool(annotations=READ_ONLY)
    def addon_diff(
        mod: ModRef,
        old: Annotated[str | None, Field(description="Old version: 'workbench', 'game' (that profile's copy) or a version number (a downloaded copy or a snapshot). Default: the closest older version available.")] = None,
        new: Annotated[str | None, Field(description="New version, same forms. Default: the newest downloaded copy.")] = None,
        path: Annotated[str | None, Field(description="Show the line diff of this one file instead of the summary, e.g. 'Scripts/Game/X.c'.")] = None,
        project: Annotated[str | None, Field(description="Also mark what the update changes for this local project: classes it modifies or inherits, resources it references, files it replaces.")] = None,
        limit: Annotated[int, Field(ge=1, le=500, description="Maximum paths listed per section.")] = 50,
    ) -> str:
        """Compare two versions of a downloaded mod: what an update changed.

        Versions come from the Workbench and game copies (each profile downloads
        separately) and from snapshots kept with addon_snapshot. Gives the text files
        changed, added and removed (grouped by folder), the script classes in them,
        binary files added, removed or resized (same-size binaries are not compared),
        resources moved or given a new GUID, and dependency changes. With path, the line
        diff of one file.
        """
        return diff(mod, old, new, path, project, limit)

    @server.tool(annotations=READ_ONLY)
    def addon_exposure(
        project: Project,
        mod: Annotated[str, Field(description="Downloaded mod: GUID, gproj ID, Workshop name or folder name; or the absolute path of a mod folder downloaded outside the profiles (a candidate mod).")],
        profile: ProfileArg = "any",
        limit: Annotated[int, Field(ge=1, le=500, description="Maximum files and resources listed.")] = 50,
    ) -> str:
        """What a local project relies on in a downloaded mod: how closely to look at its updates.

        Lists the classes the project modifies or inherits that the mod also declares
        or modifies, the files of the mod the project replaces (same path), and the
        resources of the mod the project references ({GUID}path in its prefabs, configs,
        layers and scripts). Says whether the mod is a dependency of the project.
        """
        return exposure(project, mod, profile, limit)
