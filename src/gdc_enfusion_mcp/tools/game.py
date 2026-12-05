"""Block 1: base game files (.pak archives and resource databases).

Every tool here is read-only and works on the installed game only
(<game>/addons/*/*.pak and resourceDatabase.rdb), never on the filesystem.
"""

from __future__ import annotations

import posixpath
import re
from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from gdc_enfusion_mcp import config
from gdc_enfusion_mcp.formats import pak
from gdc_enfusion_mcp.game import data
from gdc_enfusion_mcp.game.data import GameData, normalize

READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=False)
MAX_READ_BYTES = 512_000

FILE_TYPES = {
    ".c": "script", ".et": "prefab", ".ct": "component", ".gproj": "project",
    ".conf": "config", ".meta": "meta", ".ent": "world", ".layer": "layer",
    ".st": "strings", ".edds": "texture", ".xob": "model", ".layout": "ui-layout",
    ".emat": "material", ".sounds": "sound",
}

SEARCH_TYPES: dict[str, tuple[str, ...]] = {
    "prefab": (".et",), "model": (".xob",), "texture": (".edds",), "script": (".c",),
    "config": (".conf",), "material": (".emat",), "layout": (".layout",),
}
SEARCH_EXTENSIONS = tuple(e for exts in SEARCH_TYPES.values() for e in exts) + (".sounds",)

_GUID_ONLY = re.compile(r"^\{?([0-9A-Fa-f]{16})\}?$")
_GUID_REF = re.compile(r"^\{([0-9A-Fa-f]{16})\}(.*)$")


def _game() -> GameData:
    root = config.game_path()
    try:
        return data.get(str(root))
    except (FileNotFoundError, OSError, ValueError) as e:
        raise ToolError(f"Base game not readable at {root} ({e}). Set ENFUSION_GAME_PATH.") from e


def _format_size(n: int) -> str:
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.1f} KB"
    return f"{n / (1024 * 1024):.1f} MB"


def _ext(name: str) -> str:
    return posixpath.splitext(name)[1].lower()


def _pattern_ext(pattern: str) -> str:
    p = pattern.strip().lstrip("*").lower()
    return p if p.startswith(".") else "." + p


def _display_dir(game: GameData, key: str) -> str:
    """Directory path spelled as in the archives."""
    parent, parts = "", []
    for part in key.split("/") if key else []:
        parts.append(game.dirs[parent][part][0])
        parent = f"{parent}/{part}" if parent else part
    return "/".join(parts)


def browse(game: GameData, path: str = "", pattern: str | None = None) -> str:
    key = normalize(path)
    children = game.dirs.get(key)
    if children is None:
        if key in game.files:
            raise ToolError(f'"{path}" is a file, not a directory. Use game_read to read it.')
        raise ToolError(f"Directory not found in the game data: {path}")
    want = _pattern_ext(pattern) if pattern else None

    dirs, files = [], []
    for child_key, (name, is_dir) in children.items():
        if is_dir:
            dirs.append(f"  {name}/")
            continue
        if want and _ext(name) != want:
            continue
        versions = game.files[f"{key}/{child_key}" if key else child_key]
        tag = f"[{FILE_TYPES[_ext(name)]}]" if _ext(name) in FILE_TYPES else ""
        line = f"  {name:<40} {tag:<12} {_format_size(versions[0].entry.size)}"
        if len(versions) > 1:
            line += f"  (also in: {', '.join(v.addon for v in versions[1:])})"
        files.append((name.lower(), line))

    lines = [f"Game: {game.root}", f"Path: {_display_dir(game, key) or '(root)'}", ""]
    lines += sorted(dirs, key=str.lower)
    lines += [line for _, line in sorted(files)]
    lines += ["", f"Total: {len(files)} files, {len(dirs)} directories"]
    return "\n".join(lines)


def read(game: GameData, path: str, addon: str | None = None) -> str:
    key = normalize(path)
    versions = game.files.get(key)
    if not versions:
        if key in game.dirs:
            raise ToolError(f'"{path}" is a directory. Use game_browse to list its contents.')
        raise ToolError(f"File not found in the game data: {path}")
    v = game.version(path, addon)
    if v is None:
        raise ToolError(f"{path} is not in addon '{addon}'. It is in: {', '.join(x.addon for x in versions)}")
    if v.entry.size > MAX_READ_BYTES:
        raise ToolError(f"File too large: {v.entry.path} ({v.entry.size // 1024} KB). Maximum is 500 KB.")
    raw = pak.read_file(v.entry)
    if b"\x00" in raw[:8192]:
        raise ToolError(f"Binary file: {v.entry.path} ({_ext(v.entry.path)}, {len(raw)} bytes). Only text files can be read.")
    text = raw.decode("utf-8-sig", "replace")

    header = [f"// {v.entry.path} (addon {v.addon}, {v.entry.pak_path.name})"]
    ref = game.resource_name(path)
    if ref:
        header.append(f"// Resource: {ref}")
    others = [x.addon for x in versions if x is not v]
    if others:
        header.append(f"// Also in: {', '.join(others)}")
    header.append(f"// {len(raw)} bytes")
    return "\n".join(header) + "\n\n" + text


def search(game: GameData, query: str, type: str = "any", limit: int = 20) -> str:
    q = query.strip().lower()
    if not q:
        raise ToolError("Empty query.")
    exts = SEARCH_TYPES.get(type, SEARCH_EXTENSIONS)
    hits: list[tuple[int, str]] = []
    for versions in game.files.values():
        p = versions[0].entry.path
        ext = _ext(p)
        if ext not in exts:
            continue
        name = posixpath.basename(p).lower()
        if name == q or name == q + ext:
            score = 100
        elif name.startswith(q):
            score = 80
        elif q in name:
            score = 60
        elif q in p.lower():
            score = 30
        else:
            continue
        hits.append((-score, p))
    if not hits:
        kind = "" if type == "any" else type + " "
        return f'No {kind}assets found matching "{query}".'
    hits.sort(key=lambda h: (h[0], h[1].lower()))
    shown = hits[:limit]
    lines = [f"Found {len(hits)} match{'es' if len(hits) != 1 else ''} (showing {len(shown)}):", ""]
    lines += [f"  {game.resource_name(p) or p}" for _, p in shown]
    if len(hits) > limit:
        lines.append(f"\n  ... and {len(hits) - limit} more results")
    return "\n".join(lines)


def resolve(game: GameData, ref: str) -> str:
    ref = ref.strip()
    m = _GUID_ONLY.match(ref)
    if m:
        guid = m.group(1).upper()
        path = game.path_by_guid.get(guid)
        if path is None:
            raise ToolError(f"No base game resource has GUID {guid}.")
    else:
        m = _GUID_REF.match(ref)
        path = m.group(2) if m else ref
        hit = game.guid_by_path.get(normalize(path))
        if hit is None:
            where = "it exists but has no GUID" if normalize(path) in game.files else "path not found"
            raise ToolError(f"No GUID for {path} ({where}).")
        path, guid = hit
        if m and m.group(1).upper() != guid:
            return f"{{{guid}}}{path}\nWARNING: the given GUID {m.group(1).upper()} does not match."
    addons = [v.addon for v in game.versions(path)]
    lines = [f"{{{guid}}}{path}"]
    lines.append(f"In addon(s): {', '.join(addons)}" if addons else "Not present in the .pak archives.")
    return "\n".join(lines)


def register(server: MCPServer) -> None:
    @server.tool(annotations=READ_ONLY)
    def game_browse(
        path: Annotated[str, Field(description="Directory inside the game data, e.g. 'Prefabs/Weapons'. Empty for the root.")] = "",
        pattern: Annotated[str | None, Field(description="Keep only files with this extension, e.g. '*.et'.")] = None,
    ) -> str:
        """List one directory of the base game data (all .pak archives of core, data and rally merged).

        Paths are case-insensitive. Files shipped by several addons are shown once,
        with the other addons listed as "also in". Do not use filesystem tools on the
        game install directory: its files are inside .pak archives.
        """
        return browse(_game(), path, pattern)

    @server.tool(annotations=READ_ONLY)
    def game_read(
        path: Annotated[str, Field(description="File path inside the game data, e.g. 'Prefabs/World/Game/TimeAndWeatherManager.et'. A leading {GUID} is ignored.")],
        addon: Annotated[str | None, Field(description="Read the version of this addon folder (core, data, rally) instead of the default one.")] = None,
    ) -> str:
        """Read one text file from the base game .pak archives (scripts, prefabs, configs, layers...).

        By default reads the base game version (data overrides core; the Rally DLC
        only when no other addon has the file). The header gives the addon, the
        {GUID}path reference and the other addons that ship the same path.
        Binary files and files over 500 KB are refused.
        """
        return read(_game(), path, addon)

    @server.tool(annotations=READ_ONLY)
    def asset_search(
        query: Annotated[str, Field(description="Text to find in file names (then in full paths), case-insensitive.")],
        type: Annotated[
            Literal["prefab", "model", "texture", "script", "config", "material", "layout", "any"],
            Field(description="Restrict to one asset type."),
        ] = "any",
        limit: Annotated[int, Field(ge=1, le=100, description="Maximum results.")] = 20,
    ) -> str:
        """Search base game assets by file name and return their {GUID}path references.

        Matches exact name first, then name prefix, name substring, path substring.
        Results are ready to paste into .et/.layer/.conf files; a plain path is
        given when the resource has no GUID.
        """
        return search(_game(), query, type, limit)

    @server.tool(annotations=READ_ONLY)
    def game_resource(
        ref: Annotated[str, Field(description="A resource path, a GUID ('A3BAF78F6F03315B' or '{A3BAF78F6F03315B}') or a full '{GUID}path' reference.")],
    ) -> str:
        """Resolve one base game resource reference, using the game's resourceDatabase.rdb files.

        Path -> {GUID}path; GUID -> {GUID}path; {GUID}path -> checks that the GUID
        matches. Also lists the addons whose .pak archives contain the file.
        """
        return resolve(_game(), ref)
