"""Read binary files by path from one of three places: the base game, a mod in development
(project folder) or a downloaded mod. Used by the texture and terrain tools."""

from __future__ import annotations

import re
from typing import Annotated, Literal

from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

from gdc_enfusion_mcp.formats import pak
from gdc_enfusion_mcp.game.data import normalize
from gdc_enfusion_mcp.tools import addon, project
from gdc_enfusion_mcp.tools.game import _game

Source = Literal["game", "project", "addon"]

SourceArg = Annotated[Source, Field(description="game = base game data; project = a mod in development "
                                                "(where = gproj ID or folder); addon = a downloaded mod (where = its GUID or name).")]
WhereArg = Annotated[str, Field(description="Project or downloaded mod, for source='project' or 'addon'.")]


def strip_guid(path: str) -> str:
    path = path.strip().replace("\\", "/")
    if path.startswith("{") and "}" in path:
        path = path[path.index("}") + 1:]
    return path


class Files:
    """Files of one source, read by their path relative to it."""

    def __init__(self, source: str, where: str = ""):
        self.source = source
        if source == "game":
            self._game = _game()
            self.label = "game"
            return
        if not where:
            raise ToolError(f"source='{source}' needs `where`: the {'project' if source == 'project' else 'mod'}.")
        if source == "project":
            self._root = project.project_dir(where)
            self.label = f"project {self._root}"
        elif source == "addon":
            mod, _ = addon.find_mod(addon.all_mods(), where)
            self._mod_files = addon.files_of(mod).files
            self._mod_id = mod.id
            self.label = f"mod {mod.label}, {mod.guid}"
        else:
            raise ToolError(f"Unknown source '{source}'.")

    def read(self, path: str) -> bytes | None:
        """Content of the file, or None when it does not exist."""
        path = strip_guid(path)
        if self.source == "game":
            v = self._game.version(path)
            return pak.read_file(v.entry) if v else None
        if self.source == "project":
            target = project.inside(self._root, path)
            return target.read_bytes() if target.is_file() else None
        entry = self._mod_files.get(normalize(path))
        return pak.read_file(entry) if entry else None

    def find(self, folder: str, suffix: str) -> list[str]:
        """Paths (as spelled in the source) of the files under `folder` ending with `suffix`."""
        folder, suffix = normalize(strip_guid(folder)), suffix.lower()
        if self.source == "project":
            base = project.inside(self._root, folder)
            return sorted(p.relative_to(self._root.resolve()).as_posix() for p in base.rglob("*")
                          if p.is_file() and p.name.lower().endswith(suffix)) if base.is_dir() else []
        if self.source == "game":
            paths = [v[0].entry.path for k, v in self._game.files.items()
                     if k.startswith(folder + "/") and k.endswith(suffix)]
        else:
            paths = [e.path for k, e in self._mod_files.items() if k.startswith(folder + "/") and k.endswith(suffix)]
        return sorted(paths)

    def project_id(self) -> str:
        """gproj ID of the source ("" for the base game), as used in "~ID:path" resource links."""
        if self.source == "game":
            return ""
        if self.source == "addon":
            return self._mod_id
        for gproj in self._root.glob("*.gproj"):
            m = re.search(r'^\s*ID\s+"([^"]+)"', gproj.read_text(encoding="utf-8-sig", errors="replace"), re.M)
            if m:
                return m.group(1)
        raise ToolError(f"No gproj ID found in {self._root}.")

    def where(self, path: str) -> str:
        """Display name of a file of this source."""
        if self.source == "project":
            return str(project.inside(self._root, strip_guid(path)))
        return f"{strip_guid(path)} ({self.label})"
