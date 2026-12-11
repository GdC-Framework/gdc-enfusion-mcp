"""Index of the addons known on this machine, by GUID: base game, local projects, downloaded mods.

Sources:
- base game: <game>/addons/*/*.gproj (core, ArmaReforger, RallyDLC);
- local projects: Workbench's recent-projects list;
- downloaded mods: <profile>/addons/<Name>_<GUID>/ (Workbench and game profiles),
  with the name and version in ServerData.json.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from gdc_enfusion_mcp import config
from gdc_enfusion_mcp.formats import enfusion_text
from gdc_enfusion_mcp.workbench import local

# Tests set PROFILES; None means the Workbench and game profiles of config.
PROFILES: list[Path] | None = None


def profiles() -> list[Path]:
    """addons/ folders of the Workbench and game profiles, in that order."""
    if PROFILES is not None:
        return PROFILES
    return [config.workbench_profile() / "addons", config.game_profile() / "addons"]


@dataclass
class Addon:
    guid: str
    id: str
    title: str
    kind: str  # "base game", "local project", "downloaded"
    path: Path
    version: str = ""
    dependencies: tuple[str, ...] = ()


def read_gproj(path: Path) -> Addon | None:
    try:
        root = enfusion_text.parse(path.read_text(encoding="utf-8", errors="replace"), strict=False)
    except (OSError, enfusion_text.EnfusionSyntaxError):
        return None
    gp = root.child("GameProject")
    if gp is None:
        return None
    deps = gp.child("Dependencies")
    guid = (gp.get("GUID") or "").upper()
    return Addon(guid=guid, id=gp.get("ID") or "", title=gp.get("TITLE") or gp.get("ID") or "", kind="",
                 path=path, dependencies=tuple(v.upper() for v in (deps.values if deps else [])))


def known_addons() -> dict[str, Addon]:
    out: dict[str, Addon] = {}

    def add(a: Addon | None, kind: str, version: str = "") -> None:
        if a and re.fullmatch(r"[0-9A-F]{16}", a.guid) and a.guid not in out:
            a.kind, a.version = kind, version
            out[a.guid] = a

    for gproj in sorted((config.game_path() / "addons").glob("*/*.gproj")):
        add(read_gproj(gproj), "base game")
    for gproj in local.local_projects():
        if gproj.is_file():
            add(read_gproj(gproj), "local project")
    for profile in profiles():
        if not profile.is_dir():
            continue
        for d in sorted(profile.iterdir()):
            gproj = next(iter(sorted(d.glob("*.gproj"))), None) if d.is_dir() else None
            if not gproj:
                continue
            a, version = read_gproj(gproj), ""
            sd = d / "ServerData.json"
            if a and sd.is_file():
                try:
                    info = json.loads(sd.read_text(encoding="utf-8-sig"))
                    a.title = info.get("name") or a.title
                    version = (info.get("revision") or {}).get("version", "")
                except ValueError:
                    pass
            add(a, "downloaded", version)
    return out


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
