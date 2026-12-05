"""Block 4 (part 2): read-only Workbench tools, through the GDC_EnfusionMCP handler scripts.

Request parameter names are those of the Enforce request classes in
workbench/handlers/*.c (checked against the scripts, not against the TS tools).
None of these tools changes the world, the selection or the editors.
"""

from __future__ import annotations

from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from gdc_enfusion_mcp import config
from gdc_enfusion_mcp.workbench.client import NetApi, WorkbenchApiError, WorkbenchError

READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=False)


def _api() -> NetApi:
    host, port = config.net_api()
    return NetApi(host, port)


def call(func: str, params: dict | None = None) -> dict:
    try:
        return _api().handler(func, params)
    except WorkbenchApiError as e:
        if e.missing_function:
            raise ToolError("The GDC_EnfusionMCP handler scripts are not loaded in the open project "
                            "(see wb_status, wb_handlers_install).") from e
        raise ToolError(f"Workbench: {e}") from e
    except WorkbenchError as e:
        raise ToolError(str(e)) from e


def state() -> str:
    s = call("GDC_EMCP_WB_GetState")
    if s.get("mode") != "edit":
        return f"Mode: {s.get('mode')}. {s.get('message', '')}".strip()
    lines = [
        "Mode: edit" + (" (prefab edit mode)" if s.get("isPrefabEditMode") else ""),
        f"Entities in the world: {s.get('entityCount')}",
        f"Current sub-scene: {s.get('currentSubScene')}",
        # Enforce also puts "" between the items of a string array.
        f"Selected: {s.get('selectedCount')}" + (f" ({', '.join(n for n in s.get('selectedNames') or [] if n)})"
                                                 if any(s.get("selectedNames") or []) else ""),
    ]
    if s.get("boundsMin"):
        lines.append(f"World bounds: {s['boundsMin']} .. {s['boundsMax']}")
    clip = call("GDC_EMCP_WB_Clipboard", {"action": "hasCopied"})
    lines.append("Clipboard: " + ("has copied entities" if clip.get("result") else "empty"))
    return "\n".join(lines)


def entities_list(offset: int = 0, limit: int = 50, name_filter: str = "") -> str:
    r = call("GDC_EMCP_WB_ListEntities", {"offset": offset, "limit": limit, "nameFilter": name_filter})
    ents = r.get("entities") or []
    lines = [f"Entities {offset}..{offset + len(ents) - 1} of {r.get('totalCount')}"
             + (f' matching "{name_filter}"' if name_filter else "") + ":" if ents else "No entity."]
    for i, e in enumerate(ents, offset):
        lines.append(f"  [{i}] {e.get('name') or '(unnamed)'}  {e.get('className')}  at {e.get('position')}")
    if offset + len(ents) < (r.get("totalCount") or 0):
        lines.append(f"(more: offset={offset + len(ents)})")
    return "\n".join(lines)


def _who(name: str, index: int) -> dict:
    if not name and index < 0:
        raise ToolError("Give an entity name or an index (see wb_entities_list).")
    return {"name": name, "index": index}


def entity_get(name: str = "", index: int = -1, part: str = "details", component: str = "", prop: str = "") -> str:
    who = _who(name, index)
    if part == "details":
        r = call("GDC_EMCP_WB_GetEntity", who)
        set_props = [p for p in r.get("properties") or [] if isinstance(p, dict)]
        lines = [f"{r.get('name') or '(unnamed)'}  ({r.get('className')})",
                 f"Position: {r.get('position')}   Rotation: {r.get('rotation')}",
                 f"Layer: {r.get('layerID')}   Sub-scene: {r.get('subScene')}   Components: {r.get('componentCount')}",
                 f"Variables set on this entity itself: {len(set_props)} of {r.get('varCount')} "
                 "(the others come from its prefab or defaults: read them with part='property'):"]
        lines += [f"  {p['name']} = {p['value']}" for p in set_props]
        return "\n".join(lines)
    if not name:
        raise ToolError(f'part="{part}" needs the entity name.')
    if part == "components":
        r = call("GDC_EMCP_WB_Components", {"action": "list", "entityName": name})
        comps = r.get("components") or []
        return f"{r.get('componentCount', len(comps))} component(s)" + "".join(
            f"\n  [{i}] {c.get('className', c) if isinstance(c, dict) else c}" for i, c in enumerate(comps))
    if part == "properties":
        r = call("GDC_EMCP_WB_ModifyEntity", {"action": "listProperties", "name": name, "propertyPath": component})
        return f"Variables of {component or name}: {r.get('message', '')}"
    if part in ("property", "array_items"):
        if not prop:
            raise ToolError(f'part="{part}" needs prop (the variable name).')
        action = "getProperty" if part == "property" else "listArrayItems"
        r = call("GDC_EMCP_WB_ModifyEntity", {"action": action, "name": name, "propertyPath": component, "propertyKey": prop})
        owner = f"{name}.{component}" if component else name
        return f"{owner}.{prop} = {r.get('message', '')}" if part == "property" else f"{owner}.{prop}: {r.get('message', '')}"
    if part == "layer":
        r = call("GDC_EMCP_WB_Layers", {"action": "getEntityLayer", "subScene": -1, "entityName": name})
        where = r.get("path") or f"id {r.get('layerID')}"
        return f"{name}: layer {where} (sub-scene {r.get('currentSubScene')})"
    if part == "prefab":
        r = call("GDC_EMCP_WB_Prefabs", {"action": "getAncestor", "entityName": name})
        return f"{name}: prefab {r.get('ancestorPath') or '(none: not created from a prefab)'}"
    raise ToolError(f"Unknown part {part}.")


def layers_list() -> str:
    r = call("GDC_EMCP_WB_Layers", {"action": "list", "subScene": -1})
    layers = [l for l in r.get("layers") or [] if isinstance(l, dict)]
    if layers and "path" not in layers[0]:
        # Handler scripts older than the gdc-enfusion-mcp version: ids only.
        return "\n".join([f"Sub-scene {r.get('currentSubScene')} (old handler scripts: layer ids only, "
                          "update them with wb_handlers_install):"]
                         + [f"  layer {l.get('layerID')}: {l.get('entityCount')} entities" for l in layers])
    lines = [f"Sub-scene {r.get('currentSubScene')}, active layer: {r.get('activeLayer') or '(none)'}"]
    for l in layers:
        kind = "folder" if l.get("layerID", -1) < 0 else f"id {l['layerID']}, {l.get('entityCount')} entities"
        hidden = l.get("layerID", -1) >= 0 and not l.get("visible", True)  # folders report not visible
        lines.append(f"  {l['path']}  ({kind}{', hidden' if hidden else ''})")
    return "\n".join(lines)


def shape_points(name: str) -> str:
    r = call("GDC_EMCP_WB_ShapePoints", {"entityName": name})
    fmt = lambda v: f"{v.get('x', 0):.3f} {v.get('y', 0):.3f} {v.get('z', 0):.3f}"
    anchors = [a for a in r.get("anchors") or [] if isinstance(a, dict)]
    points = [p for p in r.get("points") or [] if isinstance(p, dict)]
    lines = [f"{name} ({r.get('className')}, {'closed' if r.get('isClosed') else 'open'}), world x y z",
             f"Anchors ({len(anchors)}):"] + [f"  {fmt(a)}" for a in anchors]
    lines += [f"Engine outline ({len(points)} points):"] + [f"  {fmt(p)}" for p in points]
    return "\n".join(lines)


def terrain_get(what: str = "height", x: float | None = None, z: float | None = None) -> str:
    if what == "bounds":
        r = call("GDC_EMCP_WB_Terrain", {"action": "getBounds"})
        return f"Terrain bounds: {r.get('boundsMin')} .. {r.get('boundsMax')}"
    if x is None or z is None:
        raise ToolError("what='height' needs x and z.")
    r = call("GDC_EMCP_WB_Terrain", {"action": "getHeight", "x": str(x), "z": str(z)})
    return f"Terrain height at ({x}, {z}): {r.get('height')} m"


def script_editor_get(what: str = "current_file", line: int = -1) -> str:
    if what == "current_file":
        r = call("GDC_EMCP_WB_ScriptEditor", {"action": "getCurrentFile"})
        if not r.get("currentFile"):
            return "No file open in the Script Editor."
        return f"{r['currentFile']} (line {r.get('currentLine')} of {r.get('linesCount')})"
    if what == "lines_count":
        r = call("GDC_EMCP_WB_ScriptEditor", {"action": "getLinesCount"})
        return f"{r.get('linesCount')} lines"
    if line < 0:
        raise ToolError("what='line' needs a line number.")
    r = call("GDC_EMCP_WB_ScriptEditor", {"action": "getLine", "line": line})
    return f"{line}: {r.get('lineText', '')}"


def register(server: MCPServer) -> None:
    @server.tool(annotations=READ_ONLY)
    def wb_state() -> str:
        """World Editor snapshot: mode, prefab edit mode, entity count, current sub-scene,
        selected entities, world bounds, clipboard content. Needs the handler scripts."""
        return state()

    @server.tool(annotations=READ_ONLY)
    def wb_entities_list(
        offset: Annotated[int, Field(ge=0, description="First entity index.")] = 0,
        limit: Annotated[int, Field(ge=1, le=500, description="How many entities.")] = 50,
        name_filter: Annotated[str, Field(description="Keep entities whose name contains this text.")] = "",
    ) -> str:
        """List the entities of the world open in the World Editor: index, name, class, position."""
        return entities_list(offset, limit, name_filter)

    @server.tool(annotations=READ_ONLY)
    def wb_entity_get(
        name: Annotated[str, Field(description="Entity name (required except for part='details', which also accepts index).")] = "",
        index: Annotated[int, Field(description="Entity index from wb_entities_list, for part='details' when unnamed.")] = -1,
        part: Annotated[
            Literal["details", "components", "properties", "property", "array_items", "layer", "prefab"],
            Field(description="details: class, transform, layer, variables with a value; components; properties: "
                              "variable names; property: one value; array_items: items of an array variable; "
                              "layer: its layer id; prefab: the prefab it comes from."),
        ] = "details",
        component: Annotated[str, Field(description="Component class name, to read a component's variables instead of the entity's.")] = "",
        prop: Annotated[str, Field(description="Variable name, for part='property' or 'array_items'.")] = "",
    ) -> str:
        """Read one entity of the open world (one part per call). Changes nothing."""
        return entity_get(name, index, part, component, prop)

    @server.tool(annotations=READ_ONLY)
    def wb_layers_list() -> str:
        """List the layers and folders of the current sub-scene: path, id, entity count, visibility,
        and the active layer."""
        return layers_list()

    @server.tool(annotations=READ_ONLY)
    def wb_shape_points(name: Annotated[str, Field(description="Name of a polyline or spline shape entity.")]) -> str:
        """Points of a polyline or spline shape of the open world, as the engine computes them (world x y z):
        its anchor points and its tesselated outline (GenerateTesselatedShape, the drawn curve)."""
        return shape_points(name)

    @server.tool(annotations=READ_ONLY)
    def wb_terrain_get(
        what: Annotated[Literal["height", "bounds"], Field(description="height at (x, z), or the terrain bounds.")] = "height",
        x: Annotated[float | None, Field(description="World X (m).")] = None,
        z: Annotated[float | None, Field(description="World Z (m).")] = None,
    ) -> str:
        """Read the terrain of the open world: height at a point, or its bounds."""
        return terrain_get(what, x, z)

    @server.tool(annotations=READ_ONLY)
    def wb_script_editor_get(
        what: Annotated[Literal["current_file", "lines_count", "line"], Field(description="What to read.")] = "current_file",
        line: Annotated[int, Field(description="Line number, for what='line'.")] = -1,
    ) -> str:
        """Read the Workbench Script Editor: the open file and cursor line, its line count, or one line."""
        return script_editor_get(what, line)
