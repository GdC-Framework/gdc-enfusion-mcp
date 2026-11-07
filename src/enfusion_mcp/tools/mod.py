"""Mod-level tools: Workshop identity of a mod (workshop_info)."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from enfusion_mcp.formats import enfusion_text
from enfusion_mcp.game.addons import known_addons
from enfusion_mcp.tools.project import Project, project_dir

READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=False)


def gproj_of(root: Path) -> Path:
    gprojs = sorted(root.glob("*.gproj"))
    if not gprojs:
        raise ToolError(f"No .gproj in {root}.")
    if len(gprojs) > 1:
        raise ToolError(f"Several .gproj in {root}: {', '.join(g.name for g in gprojs)}.")
    return gprojs[0]


def info(project: str) -> str:
    gproj = gproj_of(project_dir(project))
    try:
        root = enfusion_text.parse(gproj.read_text(encoding="utf-8", errors="replace"))
    except enfusion_text.EnfusionSyntaxError as e:
        raise ToolError(f"{gproj}: {e}") from e
    gp = root.child("GameProject")
    if gp is None:
        raise ToolError(f"{gproj}: no GameProject block.")
    guid = (gp.get("GUID") or "").upper()
    lines = [f"Project file: {gproj}",
             f"ID: {gp.get('ID') or '(missing)'}",
             f"GUID (Workshop mod id): {guid or '(missing)'}",
             f"Title: {gp.get('TITLE') or '(missing)'}"]
    others = [(k, v) for k, v in gp.properties if k not in ("ID", "GUID", "TITLE")]
    lines += [f"{k}: {' '.join(v)}" for k, v in others]

    addons = known_addons()
    deps = gp.child("Dependencies")
    dep_ids = [v.upper() for v in (deps.values if deps else [])]
    lines += ["", f"Dependencies ({len(dep_ids)}):"]
    for d in dep_ids:
        a = addons.get(d)
        if a:
            ver = f" {a.version}" if a.version else ""
            lines.append(f"  {d}  {a.title}{ver} ({a.kind})")
        else:
            lines.append(f"  {d}  unknown on this machine (not downloaded?)")
    for block in ("AdditionalContent",):
        node = gp.child(block)
        if node and node.values:
            lines += ["", f"{block}: " + ", ".join(
                f"{v.upper()} ({addons[v.upper()].title})" if v.upper() in addons else v for v in node.values)]
    cfgs = gp.child("Configurations")
    if cfgs:
        lines += ["", "Configurations: " + ", ".join(
            next((h for h, q in zip(c.header[1:], c.quoted[1:]) if not q), c.type) for c in cfgs.children)]
    return "\n".join(lines)


def register(server: MCPServer) -> None:
    @server.tool(annotations=READ_ONLY)
    def workshop_info(project: Project) -> str:
        """Read a mod's identity from its .gproj: ID, GUID (its Workshop mod id), title, other settings,
        and its dependencies resolved to names and versions (base game, local projects, mods downloaded
        in the Workbench or game profile)."""
        return info(project)
