"""Block 4 (part 4): Workbench tools on project resources — prefabs, resource registration,
script reload, Script Editor, Localization Editor.

Workbench APIs here take ABSOLUTE file paths (CreateEntityTemplate, RegisterResourceFile);
the TS server passed project-relative ones. Resource paths given by the user
("$SandBox:Prefabs/X.et", "{GUID}Prefabs/X.et" or "Prefabs/X.et") are resolved against the
loaded projects (GetLoadedProjects + the .gproj of Workbench's recent projects).
Every file written by Workbench is backed up first.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from enfusion_mcp.backup import backup
from enfusion_mcp.tools.wb_read import call
from enfusion_mcp.tools.wb_write import _edit_mode, loaded_projects
from enfusion_mcp.workbench import local

EDITS = ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=False)
WRITES = ToolAnnotations(read_only_hint=False, destructive_hint=True, open_world_hint=False)
READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=False)
BASE_GAME = {"ArmaReforger", "core", "RallyDLC"}

ResPath = Annotated[str, Field(description="Resource path: '$Project:Prefabs/X.et', '{GUID}Prefabs/X.et' or "
                                            "'Prefabs/X.et' (then the only open user project is used).")]


def user_projects() -> dict[str, Path]:
    """Loaded projects that are not base game, with their directory."""
    dirs = local.project_dirs()
    out = {pid: dirs[pid] for pid in loaded_projects() if pid not in BASE_GAME and pid in dirs}
    if not out:
        raise ToolError("No user project loaded in Workbench that can be located on disk (see wb_status).")
    return out


def resolve(path: str, must_exist: bool) -> tuple[str, Path]:
    """(project id, absolute path) of a resource path inside a loaded user project."""
    p = path.strip().replace("\\", "/")
    p = re.sub(r"^\{[0-9A-Fa-f]{16}\}", "", p)
    projects = user_projects()
    m = re.match(r"^\$([^:]+):(.*)$", p)
    if m:
        if m.group(1) not in projects:
            raise ToolError(f"Project '{m.group(1)}' is not a loaded user project ({', '.join(projects)}).")
        pid, rel = m.group(1), m.group(2)
    else:
        rel = p.lstrip("/")
        found = [pid for pid, d in projects.items() if (d / rel).exists()]
        if must_exist:
            if len(found) != 1:
                raise ToolError(f"'{path}' {'is in several projects' if found else 'is not in any loaded user project'}: "
                                "prefix it with $Project:.")
            pid = found[0]
        elif len(projects) == 1:
            pid = next(iter(projects))
        else:
            raise ToolError(f"Several user projects are loaded ({', '.join(projects)}): prefix the path with $Project:.")
    target = (projects[pid] / rel).resolve()
    if projects[pid].resolve() not in target.parents:
        raise ToolError(f"'{path}' points outside project {pid}.")
    if must_exist and not target.is_file():
        raise ToolError(f"File not found: {target}")
    return pid, target


# ── Prefabs ──────────────────────────────────────────────────────────────────

def prefab_create(entity: str, path: str) -> str:
    _edit_mode()
    if not path.lower().endswith(".et"):
        raise ToolError("The prefab path must end with .et")
    pid, target = resolve(path, must_exist=False)
    saved = backup([target, target.with_name(target.name + ".meta")], "prefab_create")
    target.parent.mkdir(parents=True, exist_ok=True)
    call("EMCP_WB_Prefabs", {"action": "createTemplate", "entityName": entity, "templatePath": str(target)})
    return f"Prefab created from {entity}: {target}" + (f"\nPrevious files saved to {saved}" if saved else "")


def prefab_save(entity: str) -> str:
    _edit_mode()
    anc = call("EMCP_WB_Prefabs", {"action": "getAncestor", "entityName": entity}).get("ancestorPath") or ""
    if not anc:
        raise ToolError(f"{entity} does not come from a prefab.")
    try:
        _, target = resolve(anc, must_exist=True)
    except ToolError as e:
        raise ToolError(f"The prefab of {entity} ({anc}) is not a file of a loaded user project "
                        f"(base game prefabs cannot be written): {e}") from None
    saved = backup([target], "prefab_save")
    call("EMCP_WB_Prefabs", {"action": "save", "entityName": entity})
    return f"Saved the prefab of {entity}: {target}\nPrevious version saved to {saved}"


# ── Resources ────────────────────────────────────────────────────────────────

def resource_register(path: str, build_runtime: bool = False) -> str:
    _, target = resolve(path, must_exist=True)
    meta = target.with_name(target.name + ".meta")
    saved = backup([meta], "resource_register")
    r = call("EMCP_WB_Resources", {"action": "register", "path": str(target), "buildRuntime": build_runtime})
    out = r.get("message") or "Registered."
    if meta.is_file():
        m = re.search(r'Name\s+"(\{[0-9A-F]{16}\}[^"]*)"', meta.read_text(encoding="utf-8", errors="replace"))
        out += f"\nResource: {m.group(1) if m else meta}"
    return out + (f"\nPrevious .meta saved to {saved}" if saved else "")


def resource_rebuild(path: str) -> str:
    _, target = resolve(path, must_exist=True)
    return call("EMCP_WB_Resources", {"action": "rebuild", "path": str(target)}).get("message") or "Rebuild started."


# ── Scripts ──────────────────────────────────────────────────────────────────

def reload(target: str = "scripts") -> str:
    r = call("EMCP_WB_Reload", {"target": target})
    return r.get("message") or str({k: v for k, v in r.items() if k != "status"})


def script_editor_open(path: str) -> str:
    return call("EMCP_WB_ScriptEditor", {"action": "openFile", "path": path}).get("message") or "Opened."


# ── Localization ─────────────────────────────────────────────────────────────

def localization_open(path: str) -> str:
    _, target = resolve(path, must_exist=True)
    rel = target.as_posix()
    r = call("EMCP_WB_Localization", {"action": "open", "path": rel})
    if "Unknown action" in r.get("message", ""):
        raise ToolError("Old handler scripts: update them (wb_handlers_install) and restart Workbench.")
    return r.get("message") or "Opened."


def localization_get(offset: int = 0, limit: int = 100) -> str:
    r = call("EMCP_WB_Localization", {"action": "getTable", "offset": offset, "limit": limit})
    items = [i for i in r.get("items") or [] if isinstance(i, dict)]
    total = r.get("tableItemCount", 0)
    lines = [f"String table: {total} items" + (f" (showing {offset}..{offset + len(items) - 1})" if items else "")]
    lines += [f"  {i.get('id')}: {i.get('values')}" for i in items]
    if total and not items and offset < total:
        lines.append("(the handler scripts do not list items: update them with wb_handlers_install)")
    return "\n".join(lines)


LOC_ACTIONS = ("insert", "delete", "modify")


def localization_set(action: str, item_id: str, prop: str = "", value: str = "") -> str:
    if action == "modify" and not prop:
        raise ToolError("modify needs prop, e.g. 'Target_en_us'.")
    r = call("EMCP_WB_Localization", {"action": action, "itemId": item_id, "property": prop, "value": value})
    return r.get("message") or "Done."


def localization_save(path: str) -> str:
    _, target = resolve(path, must_exist=True)
    saved = backup([target], "localization_save")
    call("EMCP_WB_Localization", {"action": "open", "path": target.as_posix()})
    r = call("EMCP_WB_Localization", {"action": "save"})
    return f"{r.get('message') or 'Saved.'} ({target})\nPrevious version saved to {saved}"


def register(server: MCPServer) -> None:
    @server.tool(annotations=WRITES)
    def wb_prefab_create(
        entity: Annotated[str, Field(description="Name of the entity of the open world to turn into a prefab.")],
        path: ResPath,
    ) -> str:
        """Create a prefab (.et) file from one entity of the open world, in a loaded user project.
        An existing file at that path is backed up first."""
        return prefab_create(entity, path)

    @server.tool(annotations=WRITES)
    def wb_prefab_save(entity: Annotated[str, Field(description="Entity whose prefab gets the entity's changes.")]) -> str:
        """Write an entity's changes into the prefab it comes from (only a prefab file of a loaded user
        project; backed up first)."""
        return prefab_save(entity)

    @server.tool(annotations=WRITES)
    def wb_resource_register(
        path: ResPath,
        build_runtime: Annotated[bool, Field(description="Also build the runtime resource.")] = False,
    ) -> str:
        """Register a file of a loaded user project in Workbench: creates its .meta (its GUID), optionally
        builds its runtime resource. An existing .meta is backed up first."""
        return resource_register(path, build_runtime)

    @server.tool(annotations=EDITS)
    def wb_resource_rebuild(path: ResPath) -> str:
        """Rebuild the runtime resource of an already registered file of a loaded user project."""
        return resource_rebuild(path)

    @server.tool(annotations=EDITS)
    def wb_reload(
        target: Annotated[Literal["scripts", "plugins", "both"], Field(description="What to recompile and reload.")] = "scripts",
    ) -> str:
        """Recompile and reload the scripts and/or the Workbench plugins."""
        return reload(target)

    @server.tool(annotations=EDITS)
    def wb_script_editor_open(path: Annotated[str, Field(description="Script resource path, e.g. 'Scripts/Game/X.c'.")]) -> str:
        """Open one script file in the Workbench Script Editor."""
        return script_editor_open(path)

    @server.tool(annotations=EDITS)
    def wb_localization_open(path: ResPath) -> str:
        """Open one string table (.st) of a loaded user project in the Localization Editor."""
        return localization_open(path)

    @server.tool(annotations=READ_ONLY)
    def wb_localization_get(
        offset: Annotated[int, Field(ge=0, description="First item.")] = 0,
        limit: Annotated[int, Field(ge=1, le=1000, description="How many items.")] = 100,
    ) -> str:
        """List the items of the string table open in the Localization Editor: id and the values set on it."""
        return localization_get(offset, limit)

    @server.tool(annotations=EDITS)
    def wb_localization_set(
        action: Annotated[Literal[LOC_ACTIONS], Field(description="insert a new id, delete one, or modify one property.")],  # type: ignore[valid-type]
        item_id: Annotated[str, Field(description="Item id, e.g. 'MYMOD-Title'.")],
        prop: Annotated[str, Field(description="modify: property, e.g. 'Target_en_us', 'Target_fr_fr', 'Comment'.")] = "",
        value: Annotated[str, Field(description="modify: new text.")] = "",
    ) -> str:
        """Change one item of the string table open in the Localization Editor (not written to disk
        until wb_localization_save)."""
        return localization_set(action, item_id, prop, value)

    @server.tool(annotations=WRITES)
    def wb_localization_save(path: ResPath) -> str:
        """Write the string table to its file (backed up first). `path` is the table opened with
        wb_localization_open."""
        return localization_save(path)
