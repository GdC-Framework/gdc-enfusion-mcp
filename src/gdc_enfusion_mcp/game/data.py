"""Read-only view of the installed base game: every addon's .pak files and GUIDs.

Addons are the subdirectories of <game>/addons (core, data, rally). Each one has
a .gproj (ID, GUID, Dependencies, AdditionalContent), .pak archives and a
resourceDatabase.rdb.

Several addons can ship the same path (an override). The default version of a
path is the base game's: addons of the main dependency chain override their
dependencies (data over core). Addons declared as AdditionalContent by another
addon (the Rally DLC) only provide the paths nobody else has; their overrides
stay reachable by naming the addon explicitly.

Paths are case-insensitive, like in the engine.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from gdc_enfusion_mcp.formats import pak, rdb

_GUID_PREFIX = re.compile(r"^\{[0-9A-Fa-f]{16}\}")
_GPROJ_ID = re.compile(r'^\s*ID\s+"([^"]*)"', re.M)
_GPROJ_GUID = re.compile(r'^\s*GUID\s+"([0-9A-Fa-f]{16})"', re.M)
_QUOTED_GUID = re.compile(r'"([0-9A-Fa-f]{16})"')


def normalize(path: str) -> str:
    """Lookup key: forward slashes, no leading/trailing slash, lowercase.

    A leading resource GUID ("{A3BAF78F6F03315B}Prefabs/...") is dropped.
    """
    p = _GUID_PREFIX.sub("", path.strip().replace("\\", "/"))
    p = re.sub(r"/+", "/", p).strip("/")
    return p.lower()


@dataclass
class Addon:
    folder: str  # directory name under addons/ (core, data, rally)
    id: str  # gproj ID (core, ArmaReforger, RallyDLC)
    guid: str
    dependencies: list[str]
    additional_content: list[str]
    paks: list[Path]
    rdb_path: Path | None
    is_additional: bool = False


@dataclass(frozen=True, slots=True)
class FileVersion:
    addon: str  # addon folder
    entry: pak.PakFile


@dataclass
class GameData:
    root: Path
    addons: list[Addon]  # highest priority first
    # normalized path -> versions, highest priority first
    files: dict[str, list[FileVersion]] = field(default_factory=dict)
    # normalized dir -> {normalized child name: (display name, is_dir)}
    dirs: dict[str, dict[str, tuple[str, bool]]] = field(default_factory=dict)
    # normalized path -> (canonical path, GUID); highest priority addon wins
    guid_by_path: dict[str, tuple[str, str]] = field(default_factory=dict)
    path_by_guid: dict[str, str] = field(default_factory=dict)

    def versions(self, path: str) -> list[FileVersion]:
        return self.files.get(normalize(path), [])

    def version(self, path: str, addon: str | None = None) -> FileVersion | None:
        versions = self.versions(path)
        if addon is None:
            return versions[0] if versions else None
        return next((v for v in versions if v.addon.lower() == addon.lower()), None)

    def resource_name(self, path: str) -> str | None:
        """Full reference "{GUID}path", or None when the path has no GUID."""
        hit = self.guid_by_path.get(normalize(path))
        return f"{{{hit[1]}}}{hit[0]}" if hit else None


def _gproj_block(text: str, name: str) -> list[str]:
    m = re.search(r"^\s*" + name + r"\s*\{([^}]*)\}", text, re.M)
    return [g.upper() for g in _QUOTED_GUID.findall(m.group(1))] if m else []


def _discover_addons(addons_dir: Path) -> list[Addon]:
    addons: list[Addon] = []
    for d in sorted(p for p in addons_dir.iterdir() if p.is_dir()):
        paks = sorted(d.glob("*.pak"), key=lambda p: p.name.lower())
        if not paks:
            continue
        gproj = next(iter(sorted(d.glob("*.gproj"))), None)
        text = gproj.read_text("utf-8", "replace") if gproj else ""
        gid, guid = _GPROJ_ID.search(text), _GPROJ_GUID.search(text)
        rdb_path = d / "resourceDatabase.rdb"
        addons.append(Addon(
            folder=d.name,
            id=gid.group(1) if gid else d.name,
            guid=guid.group(1).upper() if guid else "",
            dependencies=_gproj_block(text, "Dependencies"),
            additional_content=_gproj_block(text, "AdditionalContent"),
            paks=paks,
            rdb_path=rdb_path if rdb_path.is_file() else None,
        ))
    return _priority_order(addons)


def _priority_order(addons: list[Addon]) -> list[Addon]:
    """Highest priority first: main chain from dependents to dependencies, then DLC."""
    extra = {g for a in addons for g in a.additional_content}
    main = [a for a in addons if a.guid not in extra]
    dlc = [a for a in addons if a.guid in extra]
    for a in dlc:
        a.is_additional = True
    by_guid = {a.guid: a for a in main}
    ordered: list[Addon] = []  # dependencies first

    def visit(a: Addon) -> None:
        if a in ordered:
            return
        for dep in a.dependencies:
            if dep in by_guid:
                visit(by_guid[dep])
        ordered.append(a)

    for a in main:
        visit(a)
    return list(reversed(ordered)) + dlc


def load(root: Path) -> GameData:
    addons_dir = root / "addons"
    if not addons_dir.is_dir():
        raise FileNotFoundError(f"no addons directory in {root}")
    addons = _discover_addons(addons_dir)
    if not addons:
        raise FileNotFoundError(f"no .pak archives under {addons_dir}")
    game = GameData(root, addons)

    for addon in addons:
        for pak_path in addon.paks:
            for entry in pak.read_index(pak_path):
                game.files.setdefault(normalize(entry.path), []).append(FileVersion(addon.folder, entry))
        if addon.rdb_path:
            for e in rdb.parse(addon.rdb_path.read_bytes()).entries:
                if e.guid:
                    game.guid_by_path.setdefault(e.path.lower(), (e.path, e.guid))
                    game.path_by_guid.setdefault(e.guid, e.path)

    # Directory tree, spelled like the default version of each file.
    game.dirs[""] = {}
    for versions in game.files.values():
        parts = versions[0].entry.path.split("/")
        parent = ""
        for i, part in enumerate(parts):
            is_dir = i < len(parts) - 1
            key = part.lower()
            game.dirs[parent].setdefault(key, (part, is_dir))
            if is_dir:
                parent = f"{parent}/{key}" if parent else key
                game.dirs.setdefault(parent, {})
    return game


@lru_cache(maxsize=2)
def get(root: str) -> GameData:
    """Cached GameData for a game install (built on first use)."""
    return load(Path(root))
