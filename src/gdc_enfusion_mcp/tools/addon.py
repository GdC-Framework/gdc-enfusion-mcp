"""Files of the mods downloaded on this machine (Workbench and game profiles).

Each downloaded mod is <profile>/addons/<Name>_<GUID>/ with a .gproj, ServerData.json
(name, version), its .pak archive(s) and resourceDatabase.rdb (its GUIDs). Every tool
here is read-only and reads the archives, never an unpacked copy.

The same mod can be in both profiles with different versions (the game and the
Workbench download separately). By default the newest version is used; `profile`
picks one profile.
"""

from __future__ import annotations

import json
import posixpath
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

from gdc_enfusion_mcp import config
from gdc_enfusion_mcp.formats import pak, rdb
from gdc_enfusion_mcp.game import addons, data
from gdc_enfusion_mcp.game.data import normalize
from gdc_enfusion_mcp.tools.game import FILE_TYPES, MAX_READ_BYTES, READ_ONLY, SEARCH_TYPES, _ext, _format_size, _pattern_ext

Profile = Literal["any", "workbench", "game"]
PROFILE_NAMES = ("workbench", "game")  # same order as addons.profiles()

_GPROJ_GUID = re.compile(r'^\s*GUID\s+"([0-9A-Fa-f]{16})"', re.M)
_GPROJ_ID = re.compile(r'^\s*ID\s+"([^"]*)"', re.M)


@dataclass
class Mod:
    guid: str
    id: str
    name: str
    version: str
    folder: Path
    profile: str
    paks: list[Path]

    @property
    def label(self) -> str:
        return f"{self.name} {self.version or '(no version)'} [{self.profile}]"


@dataclass
class ModFiles:
    # normalized path -> pak entry
    files: dict[str, pak.PakFile] = field(default_factory=dict)
    # normalized dir -> {normalized child name: (display name, is_dir)}
    dirs: dict[str, dict[str, tuple[str, bool]]] = field(default_factory=lambda: {"": {}})
    # normalized path -> GUID
    guids: dict[str, str] = field(default_factory=dict)


def _version_key(v: str) -> tuple:
    return tuple(int(x) if x.isdigit() else -1 for x in re.split(r"[.\-]", v)) if v else ()


def _read_mod(folder: Path, profile: str) -> Mod | None:
    paks = sorted(folder.glob("*.pak"), key=lambda p: p.name.lower())
    gproj = next(iter(sorted(folder.glob("*.gproj"))), None)
    if not paks or gproj is None:
        return None
    text = gproj.read_text("utf-8", "replace")
    guid, gid = _GPROJ_GUID.search(text), _GPROJ_ID.search(text)
    name, version = (gid.group(1) if gid else folder.name), ""
    sd = folder / "ServerData.json"
    if sd.is_file():
        try:
            info = json.loads(sd.read_text(encoding="utf-8-sig"))
            name = info.get("name") or name
            version = (info.get("revision") or {}).get("version", "") or ""
        except ValueError:
            pass
    return Mod(guid=guid.group(1).upper() if guid else "", id=gid.group(1) if gid else "", name=name,
               version=version, folder=folder, profile=profile, paks=paks)


def all_mods() -> list[Mod]:
    """Every downloaded mod folder of both profiles."""
    out = []
    for profile, root in zip(PROFILE_NAMES, addons.profiles()):
        if root.is_dir():
            for d in sorted(p for p in root.iterdir() if p.is_dir()):
                m = _read_mod(d, profile)
                if m:
                    out.append(m)
    return out


def select(mods: list[Mod], profile: Profile = "any") -> list[Mod]:
    """One folder per mod: the given profile's, or the newest version (Workbench on a tie)."""
    best: dict[str, Mod] = {}
    for m in mods:
        if profile != "any" and m.profile != profile:
            continue
        key = m.guid or str(m.folder)
        cur = best.get(key)
        if cur is None or _version_key(m.version) > _version_key(cur.version):
            best[key] = m
    return sorted(best.values(), key=lambda m: m.name.lower())


def mod_folder(ref: str) -> Mod | None:
    """A mod downloaded outside the profiles (an old version fetched from the Workshop, a candidate mod),
    given by the absolute path of its folder; None when `ref` is not such a path."""
    p = Path(ref.strip().strip('"'))
    if not p.is_absolute() or not p.is_dir():
        return None
    m = _read_mod(p, "folder")
    if m is None:
        raise ToolError(f"{p}: no .gproj or no .pak archive, not a downloaded mod folder.")
    return m


def find_mod(mods: list[Mod], ref: str, profile: Profile = "any") -> tuple[Mod, list[Mod]]:
    """The mod named by `ref` (GUID, gproj ID, Workshop name or folder name) and its other copies."""
    r = ref.strip().strip("{}").lower()
    hits = [m for m in mods if r in (m.guid.lower(), m.id.lower(), m.name.lower(), m.folder.name.lower())]
    if not hits:
        partial = sorted({m.name for m in mods if r in m.name.lower() or r in m.folder.name.lower()})
        hint = f" Did you mean: {', '.join(partial[:10])}?" if partial else ""
        raise ToolError(f'No downloaded mod named "{ref}".{hint}')
    if len({m.guid for m in hits}) > 1:
        names = ", ".join(sorted(f"{m.name} ({m.guid})" for m in hits))
        raise ToolError(f'"{ref}" names several mods: {names}. Use the GUID.')
    chosen = select(hits, profile)
    if not chosen:
        raise ToolError(f'"{ref}" is not downloaded in the {profile} profile '
                        f"(it is in: {', '.join(sorted({m.profile for m in hits}))}).")
    return chosen[0], [m for m in hits if m is not chosen[0]]


@lru_cache(maxsize=64)
def _files(folder: str, stamp: tuple) -> ModFiles:
    d = Path(folder)
    mf = ModFiles()
    for pak_path in sorted(d.glob("*.pak"), key=lambda p: p.name.lower()):
        for entry in pak.read_index(pak_path):
            mf.files.setdefault(normalize(entry.path), entry)
    rdb_path = d / "resourceDatabase.rdb"
    if rdb_path.is_file():
        for e in rdb.parse(rdb_path.read_bytes()).entries:
            if e.guid and not e.flags & rdb.FLAG_DIRECTORY:  # version 6 files can lack 0x04
                mf.guids.setdefault(e.path.lower(), e.guid)
    for entry in mf.files.values():
        parts, parent = entry.path.split("/"), ""
        for i, part in enumerate(parts):
            is_dir = i < len(parts) - 1
            mf.dirs[parent].setdefault(part.lower(), (part, is_dir))
            if is_dir:
                parent = f"{parent}/{part.lower()}" if parent else part.lower()
                mf.dirs.setdefault(parent, {})
    return mf


def files_of(mod: Mod) -> ModFiles:
    stamp = tuple((p.name, p.stat().st_mtime_ns, p.stat().st_size) for p in mod.paks)
    return _files(str(mod.folder), stamp)


def _ref(mf: ModFiles, entry: pak.PakFile) -> str:
    guid = mf.guids.get(entry.path.lower())
    return f"{{{guid}}}{entry.path}" if guid else entry.path


def _base_game_has(path: str) -> bool:
    try:
        return bool(data.get(str(config.game_path())).versions(path))
    except (FileNotFoundError, OSError, ValueError):
        return False


# ── Operations ───────────────────────────────────────────────────────────────

def browse(mod_ref: str, path: str = "", pattern: str | None = None, profile: Profile = "any") -> str:
    mod, _ = find_mod(all_mods(), mod_ref, profile)
    mf = files_of(mod)
    key = normalize(path)
    children = mf.dirs.get(key)
    if children is None:
        if key in mf.files:
            raise ToolError(f'"{path}" is a file, not a directory. Use addon_read to read it.')
        raise ToolError(f"Directory not found in {mod.label}: {path}")
    want = _pattern_ext(pattern) if pattern else None
    dirs, files = [], []
    for child, (name, is_dir) in children.items():
        if is_dir:
            dirs.append(f"  {name}/")
        elif not want or _ext(name) == want:
            entry = mf.files[f"{key}/{child}" if key else child]
            tag = f"[{FILE_TYPES[_ext(name)]}]" if _ext(name) in FILE_TYPES else ""
            files.append((name.lower(), f"  {name:<40} {tag:<12} {_format_size(entry.size)}"))
    shown = entry_dir(mf, key) or "(root)"
    lines = [f"Mod: {mod.label} — {mod.guid}", f"Folder: {mod.folder}", f"Path: {shown}", ""]
    lines += sorted(dirs, key=str.lower) + [line for _, line in sorted(files)]
    lines += ["", f"Total: {len(files)} files, {len(dirs)} directories"]
    return "\n".join(lines)


def entry_dir(mf: ModFiles, key: str) -> str:
    """Directory path spelled as in the archive."""
    parent, parts = "", []
    for part in key.split("/") if key else []:
        parts.append(mf.dirs[parent][part][0])
        parent = f"{parent}/{part}" if parent else part
    return "/".join(parts)


def read(mod_ref: str, path: str, profile: Profile = "any") -> str:
    mod, others = find_mod(all_mods(), mod_ref, profile)
    mf = files_of(mod)
    key = normalize(path)
    entry = mf.files.get(key)
    if entry is None:
        if key in mf.dirs:
            raise ToolError(f'"{path}" is a directory. Use addon_browse to list its contents.')
        raise ToolError(f"File not found in {mod.label}: {path}")
    if entry.size > MAX_READ_BYTES:
        raise ToolError(f"File too large: {entry.path} ({entry.size // 1024} KB). Maximum is 500 KB.")
    raw = pak.read_file(entry)
    if b"\x00" in raw[:8192]:
        raise ToolError(f"Binary file: {entry.path} ({_ext(entry.path)}, {len(raw)} bytes). Only text files can be read.")
    header = [f"// {entry.path} (mod {mod.label}, {mod.guid}, {entry.pak_path.name})"]
    if mf.guids.get(entry.path.lower()):
        header.append(f"// Resource: {_ref(mf, entry)}")
    for o in others:
        other = files_of(o).files.get(key)
        state = "file absent" if other is None else ("identical" if pak.read_file(other) == raw else "different content")
        header.append(f"// Other copy: {o.label} ({state})")
    if _base_game_has(path):
        header.append("// The base game also has this path: this file overrides it.")
    header.append(f"// {len(raw)} bytes")
    return "\n".join(header) + "\n\n" + raw.decode("utf-8-sig", "replace")


def search(query: str, mod_ref: str | None = None, type: str = "any", limit: int = 50,
           profile: Profile = "any") -> str:
    q = normalize(query)
    if not q:
        raise ToolError("Empty query.")
    mods = all_mods()
    targets = [find_mod(mods, mod_ref, profile)[0]] if mod_ref else select(mods, profile)
    exts = SEARCH_TYPES.get(type)
    hits: list[tuple[int, str, str]] = []
    for mod in targets:
        mf = files_of(mod)
        for key, entry in mf.files.items():
            if exts and _ext(key) not in exts:
                continue
            name = posixpath.basename(key)
            if key == q:
                score = 100
            elif "/" not in q and name == q:
                score = 90
            elif name.startswith(q):
                score = 70
            elif q in name:
                score = 60
            elif q in key:
                score = 30
            else:
                score = 0
            if score:
                hits.append((-score, mod.name.lower(), f"  {mod.label}: {_ref(mf, entry)}"))
    scope = mod_ref or f"{len(targets)} downloaded mods"
    if not hits:
        out = f'No file matching "{query}" in {scope}.'
    else:
        hits.sort()
        shown = hits[:limit]
        out = "\n".join([f"{len(hits)} file(s) matching \"{query}\" in {scope} (showing {len(shown)}):", ""]
                        + [h[2] for h in shown]
                        + ([f"\n  ... and {len(hits) - limit} more"] if len(hits) > limit else []))
    if "/" in q and _base_game_has(q):
        out += "\n\nThe base game also has this path: the mods listed above override it."
    return out


ModRef = Annotated[str, Field(description="Downloaded mod: GUID, gproj ID, Workshop name or folder name, e.g. 'WCS_Armaments' or '629B2BA37EFFD577'.")]
ProfileArg = Annotated[Profile, Field(description="any = newest version among the Workbench and game profiles; workbench or game = that profile only.")]


def register(server: MCPServer) -> None:
    @server.tool(annotations=READ_ONLY)
    def addon_browse(
        mod: ModRef,
        path: Annotated[str, Field(description="Directory inside the mod, e.g. 'Prefabs/Vehicles'. Empty for the root.")] = "",
        pattern: Annotated[str | None, Field(description="Keep only files with this extension, e.g. '*.et'.")] = None,
        profile: ProfileArg = "any",
    ) -> str:
        """List one directory of a downloaded mod's .pak archive(s) (Workbench or game profile).

        For local projects use project_browse; for the base game, game_browse.
        """
        return browse(mod, path, pattern, profile)

    @server.tool(annotations=READ_ONLY)
    def addon_read(
        mod: ModRef,
        path: Annotated[str, Field(description="File path inside the mod, e.g. 'Worlds/X_Layers/default.layer'. A leading {GUID} is ignored.")],
        profile: ProfileArg = "any",
    ) -> str:
        """Read one text file from a downloaded mod's .pak archive(s): prefabs, layers, configs, scripts.

        The header gives the mod version and profile, the {GUID}path reference, the
        other downloaded copy of the mod if any, and whether the file overrides a
        base game file. Binary files and files over 500 KB are refused.
        """
        return read(mod, path, profile)

    @server.tool(annotations=READ_ONLY)
    def addon_search(
        query: Annotated[str, Field(description="A full path (e.g. 'Prefabs/Vehicles/Wheeled/Ural4320/Ural4320.et') to find which mods ship it, or part of a file name or path.")],
        mod: Annotated[str | None, Field(description="Search only this downloaded mod.")] = None,
        type: Annotated[
            Literal["prefab", "model", "texture", "script", "config", "material", "layout", "any"],
            Field(description="Restrict to one asset type."),
        ] = "any",
        limit: Annotated[int, Field(ge=1, le=200, description="Maximum results.")] = 50,
        profile: ProfileArg = "any",
    ) -> str:
        """Find files by path or name in the downloaded mods, e.g. which mods override a base game prefab.

        Matches the exact path first, then the file name, name prefix, name substring and
        path substring. Each result gives the mod (name, version, profile) and the
        {GUID}path reference. Searches file paths only, not file contents.
        """
        return search(query, mod, type, limit, profile)
