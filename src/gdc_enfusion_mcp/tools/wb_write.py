"""Block 4 (part 3): Workbench tools that change something.

World Editor changes (entities, components, selection, clipboard) are made in the
open world and stay undoable (wb_editor undo) until the world is saved. Tools that
write files (world save, prefab templates, resource registration) back the files
up first (gdc_enfusion_mcp.backup).
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from gdc_enfusion_mcp.backup import backup
from gdc_enfusion_mcp.tools.wb_read import _api, call
from gdc_enfusion_mcp.workbench import local
from gdc_enfusion_mcp.workbench.client import WorkbenchError

EDITS = ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=False)
DESTRUCTIVE = ToolAnnotations(read_only_hint=False, destructive_hint=True, open_world_hint=False)

Vec = Annotated[str, Field(description='Three numbers separated by spaces, e.g. "100 2.5 -40".')]


def _vec(value: str, what: str) -> str:
    parts = value.replace(",", " ").split()
    try:
        if len(parts) != 3:
            raise ValueError
        [float(p) for p in parts]
    except ValueError:
        raise ToolError(f'{what} must be three numbers, e.g. "100 2.5 -40" (got "{value}").') from None
    return " ".join(parts)


def _edit_mode() -> None:
    s = call("GDC_EMCP_WB_GetState")
    if s.get("mode") != "edit":
        raise ToolError("The World Editor is not in edit mode with a world open (see wb_state; wb_editor stop).")


def entity_create(prefab: str, position: str, rotation: str = "0 0 0", name: str = "", layer_id: int = -1) -> str:
    _edit_mode()
    r = call("GDC_EMCP_WB_CreateEntity", {"prefab": prefab, "position": _vec(position, "position"),
                                      "rotation": _vec(rotation, "rotation"), "name": name, "layerID": layer_id})
    return r.get("message") or f"Created {name or 'entity'} from {prefab}."


def entity_delete(name: str) -> str:
    _edit_mode()
    return call("GDC_EMCP_WB_DeleteEntity", {"name": name}).get("message") or f"Deleted {name}."


ENTITY_ACTIONS = {
    "move": "move", "rotate": "rotate", "rename": "rename", "reparent": "reparent",
    "set_property": "setProperty", "clear_property": "clearProperty",
    "add_array_item": "addArrayItem", "remove_array_item": "removeArrayItem", "set_object_class": "setObjectClass",
}


def entity_set(name: str, action: str, value: str = "", container: str = "", prop: str = "", index: int = -1) -> str:
    _edit_mode()
    if action in ("move", "rotate"):
        value = _vec(value, "value")
    if action in ("rename", "reparent", "set_property", "add_array_item", "set_object_class") and not value:
        raise ToolError(f"action '{action}' needs a value.")
    if action not in ("move", "rotate", "rename", "reparent") and not prop:
        raise ToolError(f"action '{action}' needs prop (the variable name).")
    if action == "remove_array_item" and index < 0:
        raise ToolError("remove_array_item needs index.")
    r = call("GDC_EMCP_WB_ModifyEntity", {"name": name, "action": ENTITY_ACTIONS[action], "value": value,
                                      "propertyPath": container, "propertyKey": prop, "memberIndex": index})
    return r.get("message") or "Done."


def component_set(name: str, action: str, component_class: str = "", component_index: int = -1) -> str:
    _edit_mode()
    if action == "add" and not component_class:
        raise ToolError("add needs component_class.")
    if action == "remove" and not component_class and component_index < 0:
        raise ToolError("remove needs component_class or component_index (see wb_entity_get part='components').")
    r = call("GDC_EMCP_WB_Components", {"entityName": name, "action": action, "componentClass": component_class,
                                    "componentIndex": component_index})
    return r.get("message") or "Done."


def selection_set(action: str, name: str = "") -> str:
    _edit_mode()
    if action != "clear" and not name:
        raise ToolError(f"{action} needs an entity name.")
    r = call("GDC_EMCP_WB_SelectEntity", {"action": action, "name": name})
    return (r.get("message") or "Done.") + f" Selected now: {r.get('selectedCount', '?')}."


CLIPBOARD = {"copy": "copy", "cut": "cut", "paste": "paste", "paste_at_cursor": "pasteAtCursor", "duplicate": "duplicate"}


def clipboard(action: str) -> str:
    _edit_mode()
    return call("GDC_EMCP_WB_Clipboard", {"action": CLIPBOARD[action]}).get("message") or "Done."


def editor(action: str, debug: bool = False, fullscreen: bool = False) -> str:
    r = call("GDC_EMCP_WB_EditorControl", {"action": action, "debugMode": debug, "fullScreen": fullscreen})
    return r.get("message") or "Done."


def open_resource(path: str) -> str:
    return call("GDC_EMCP_WB_EditorControl", {"action": "openResource", "path": path}).get("message") or "Done."


def loaded_projects() -> list[str]:
    try:
        return list(_api().call("GetLoadedProjects", timeout=5).get("Loaded Projects") or [])
    except WorkbenchError:
        return []


def resolve_world(raw: str) -> Path:
    """GetWorldPath may answer an absolute path or a project-relative one ('$Project:worlds/x.ent' or 'worlds/x.ent')."""
    p = Path(raw)
    if p.is_absolute() and p.is_file():
        return p
    rel = raw.split(":", 1)[1] if raw.startswith("$") and ":" in raw else raw
    dirs = local.project_dirs()
    found = [dirs[pid] / rel for pid in loaded_projects() if pid in dirs and (dirs[pid] / rel).is_file()]
    if len(found) != 1:
        raise ToolError(f"Cannot locate the open world file '{raw}' on disk "
                        f"({'several' if found else 'no'} match among the loaded projects).")
    return found[0]


LAYER_ACTIONS = {"create": "create", "create_folder": "createFolder", "rename": "rename", "delete": "delete",
                 "set_active": "setActive", "set_parent": "setParent", "move_entity": "moveEntity"}


def layers_set(action: str, path: str = "", name: str = "", parent_path: str = "", entity: str = "") -> str:
    _edit_mode()
    r = call("GDC_EMCP_WB_Layers", {"action": LAYER_ACTIONS[action], "subScene": -1, "path": path, "name": name,
                                "parentPath": parent_path, "entityName": entity})
    if "activeLayer" not in r:
        raise ToolError("The handler scripts loaded in Workbench are the old version without layer editing: "
                        "update them with wb_handlers_install and restart Workbench.")
    return f"{r.get('message')} (active layer: {r.get('activeLayer') or 'none'})"


def world_files(world_path: Path) -> list[Path]:
    """Files written when a world is saved: the .ent, its .meta and the <name>_Layers folder."""
    return [world_path, world_path.with_name(world_path.name + ".meta"), world_path.with_name(world_path.stem + "_Layers")]


def world_save() -> str:
    s = call("GDC_EMCP_WB_GetState")
    if s.get("mode") != "edit":
        raise ToolError("No world open in edit mode (see wb_state).")
    raw = s.get("worldPath") or ""
    if not raw:
        raise ToolError("The handler scripts do not report the open world's file, so it cannot be backed up "
                        "before saving: update them (wb_handlers_install, then restart Workbench), or save in "
                        "Workbench yourself.")
    world = resolve_world(raw)
    saved = backup(world_files(world), "world_save")
    r = call("GDC_EMCP_WB_EditorControl", {"action": "save"})
    return f"{r.get('message') or 'Saved.'} ({world})\nBackup of the previous files: {saved}"


def register(server: MCPServer) -> None:
    @server.tool(annotations=EDITS)
    def wb_entity_create(
        prefab: Annotated[str, Field(description="Prefab resource, '{GUID}path' or path (see asset_search).")],
        position: Vec,
        rotation: Annotated[str, Field(description='Angles "x y z" in degrees.')] = "0 0 0",
        name: Annotated[str, Field(description="Entity name (optional).")] = "",
        layer_id: Annotated[int, Field(description="Target layer id; -1 = active layer.")] = -1,
    ) -> str:
        """Create one entity from a prefab in the open world (undoable until the world is saved)."""
        return entity_create(prefab, position, rotation, name, layer_id)

    @server.tool(annotations=DESTRUCTIVE)
    def wb_entity_delete(name: Annotated[str, Field(description="Entity name.")]) -> str:
        """Delete one entity of the open world, by name (undoable until the world is saved)."""
        return entity_delete(name)

    @server.tool(annotations=EDITS)
    def wb_entity_set(
        name: Annotated[str, Field(description="Entity name.")],
        action: Annotated[Literal[tuple(ENTITY_ACTIONS)], Field(description=(  # type: ignore[valid-type]
            "move/rotate: value = 'x y z'; rename: value = new name; reparent: value = parent entity name; "
            "set_property: prop = value (a string list takes comma-separated values); "
            "clear_property: prop back to its prefab/default value; "
            "add_array_item: value = class of the new object in array prop; remove_array_item: index in "
            "array prop; set_object_class: value = new class of object prop, created if still empty."))],
        value: Annotated[str, Field(description="New value (see action).")] = "",
        container: Annotated[str, Field(description="Path of the container holding prop, dot-separated "
                                                    "(empty = the entity itself); name:index for an item of an "
                                                    "object array, e.g. 'm_missionEvents:0.m_instructions:1'.")] = "",
        prop: Annotated[str, Field(description="Variable name, for the property and array actions.")] = "",
        index: Annotated[int, Field(description="Array index (remove_array_item; add_array_item: -1 = end, "
                                                "give the index in a nested array).")] = -1,
    ) -> str:
        """Change one thing on one entity of the open world (undoable until the world is saved)."""
        return entity_set(name, action, value, container, prop, index)

    @server.tool(annotations=EDITS)
    def wb_component_set(
        name: Annotated[str, Field(description="Entity name.")],
        action: Annotated[Literal["add", "remove"], Field(description="Add or remove a component.")],
        component_class: Annotated[str, Field(description="Component class (add; or remove the first of this class).")] = "",
        component_index: Annotated[int, Field(description="Component index to remove (wb_entity_get part='components').")] = -1,
    ) -> str:
        """Add a component to, or remove one from, an entity of the open world."""
        return component_set(name, action, component_class, component_index)

    @server.tool(annotations=EDITS)
    def wb_selection_set(
        action: Annotated[Literal["select", "add", "deselect", "clear"], Field(description="select replaces the selection; add adds to it.")],
        name: Annotated[str, Field(description="Entity name (select, add, deselect).")] = "",
    ) -> str:
        """Change the World Editor selection."""
        return selection_set(action, name)

    @server.tool(annotations=DESTRUCTIVE)
    def wb_layers_set(
        action: Annotated[Literal[tuple(LAYER_ACTIONS)], Field(description=(  # type: ignore[valid-type]
            "create / create_folder: name under parent_path; rename: path -> name; delete: path (and what it "
            "holds); set_active: path; set_parent: path under parent_path; move_entity: entity to layer path."))],
        path: Annotated[str, Field(description="Layer or folder path, as listed by wb_layers_list.")] = "",
        name: Annotated[str, Field(description="Name, for create, create_folder, rename.")] = "",
        parent_path: Annotated[str, Field(description="Parent path, for create, create_folder, set_parent.")] = "",
        entity: Annotated[str, Field(description="Entity name, for move_entity.")] = "",
    ) -> str:
        """Change the layers of the current sub-scene (one change per call). Needs the gdc-enfusion-mcp
        version of the handler scripts."""
        return layers_set(action, path, name, parent_path, entity)

    @server.tool(annotations=EDITS)
    def wb_clipboard(
        action: Annotated[Literal[tuple(CLIPBOARD)], Field(description="Acts on the selected entities.")],  # type: ignore[valid-type]
    ) -> str:
        """World Editor clipboard on the selected entities: copy, cut, paste, paste at the cursor, duplicate.
        duplicate goes through the clipboard and overwrites it (a previous copy is lost; with nothing
        selected, it empties the clipboard)."""
        return clipboard(action)

    @server.tool(annotations=EDITS)
    def wb_editor(
        action: Annotated[Literal["play", "stop", "undo", "redo"], Field(description="play: enter game mode; stop: back to edit mode.")],
        debug: Annotated[bool, Field(description="play: debug mode.")] = False,
        fullscreen: Annotated[bool, Field(description="play: full screen.")] = False,
    ) -> str:
        """World Editor commands: play / stop the world, undo / redo the last edit."""
        return editor(action, debug, fullscreen)

    @server.tool(annotations=EDITS)
    def wb_open_resource(path: Annotated[str, Field(description="Resource path, e.g. 'worlds/MyWorld.ent' or a prefab.")]) -> str:
        """Open one resource in its Workbench editor (a world in the World Editor, a prefab, a script...)."""
        return open_resource(path)

    @server.tool(annotations=DESTRUCTIVE)
    def wb_world_save() -> str:
        """Save the world open in the World Editor to its own file, after backing up its .ent, .meta and
        _Layers folder. There is no 'save as': the handler script cannot do it."""
        return world_save()
