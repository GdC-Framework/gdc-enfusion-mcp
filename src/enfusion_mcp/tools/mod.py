"""Mod-level tools: Workshop identity of a mod (workshop_info), local server config (server_config)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Annotated

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from enfusion_mcp import config
from enfusion_mcp.backup import backup
from enfusion_mcp.formats import enfusion_text
from enfusion_mcp.game import data
from enfusion_mcp.game.addons import dependency_closure, known_addons, read_gproj
from enfusion_mcp.tools.project import Project, _metas, meta_info, project_dir
from enfusion_mcp.workbench import local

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


def write_server_config(project: str, output: str, name: str, scenario: str, max_players: int = 8, port: int = 2001,
                  a2s_port: int = 17777, password: str = "", visible: bool = False) -> str:
    """Write a dedicated-server config (server.json) to run one mod and its dependencies locally.

    Keys follow the BI wiki page "Arma Reforger:Server Config" (revision of 06/11/2026): bindAddress,
    bindPort, publicAddress, publicPort, a2s, game{...}. The TS server wrote the pre-1.0 keys
    (gameHostBindPort, gameHostRegisterPort, dedicatedServerId, region).
    """
    root = project_dir(project).resolve()
    out = Path(output).resolve()
    if out.suffix.lower() != ".json":
        raise ToolError("The output file must end with .json.")
    if root == out.parent or root in out.parents:
        raise ToolError(f"Refusing to write inside the mod folder ({root}): the file would be published with the mod.")
    for other in local.project_dirs().values():
        if other.resolve() == out.parent or other.resolve() in out.parents:
            raise ToolError(f"Refusing to write inside a mod folder ({other}).")
    gp = read_gproj(gproj_of(root))
    if gp is None or not gp.guid:
        raise ToolError("The mod's .gproj has no GUID.")
    ref = re.match(r"^\{([0-9A-Fa-f]{16})\}(.+\.conf)$", scenario.strip())
    if not ref:
        raise ToolError("scenario must be a mission header reference '{GUID}Missions/Name.conf'.")
    addons = known_addons()
    deps, unknown = dependency_closure(gp, addons)
    notes = []
    sguid = ref.group(1).upper()
    game = data.get(str(config.game_path()))
    own = {meta_info(m.with_suffix(""))[0] for m in _metas(root) if meta_info(m.with_suffix(""))}
    if sguid not in game.path_by_guid and sguid not in own:
        notes.append(f"Note: scenario {sguid} is not a resource of the base game or of this mod "
                     "(it may come from a dependency).")
    mods = [{"modId": gp.guid, "name": gp.title or gp.id, "version": ""}]
    for a in deps:
        if a.kind != "base game":
            mods.append({"modId": a.guid, "name": a.title, "version": a.version})
    for u in unknown:
        notes.append(f"Note: dependency {u} is unknown on this machine; the server downloads it if it is published.")
    cfg = {
        "bindAddress": "",
        "bindPort": port,
        "publicAddress": "",
        "publicPort": port,
        "a2s": {"address": "", "port": a2s_port},
        "game": {
            "name": name,
            "password": password,
            "passwordAdmin": "",
            "admins": [],
            "scenarioId": f"{{{sguid}}}{ref.group(2)}",
            "maxPlayers": max_players,
            "visible": visible,
            "gameProperties": {
                "serverMaxViewDistance": 1600,
                "networkViewDistance": 1500,
                "disableThirdPerson": False,
                "fastValidation": True,
                "battlEye": False,
            },
            "mods": mods,
        },
    }
    text = json.dumps(cfg, indent="\t", ensure_ascii=False) + "\n"
    saved = backup([out], "server_config") if out.exists() else None
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    lines = [f"Written: {out}", f"Mods: {', '.join(m['name'] + (' ' + m['version'] if m['version'] else '') for m in mods)}"]
    if saved:
        lines.append(f"Previous version saved to {saved}")
    lines += notes
    lines.append("Mod versions are those installed on this machine. BattlEye is off (local test).")
    # Mods are searched in profile/addons, <exe>/addons and -addonsDir folders (wiki: Startup Parameters).
    lines.append(f'Start the server with: ArmaReforgerServer.exe -config "{out}" -addonsDir "{root.parent}" -maxFPS 60'
                 f"  (-addonsDir lets it load {root.name}, which is not downloadable if unpublished)")
    return "\n".join(lines)


def register(server: MCPServer) -> None:
    @server.tool(annotations=READ_ONLY)
    def workshop_info(project: Project) -> str:
        """Read a mod's identity from its .gproj: ID, GUID (its Workshop mod id), title, other settings,
        and its dependencies resolved to names and versions (base game, local projects, mods downloaded
        in the Workbench or game profile)."""
        return info(project)

    @server.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=True, open_world_hint=False))
    def server_config(
        project: Project,
        output: Annotated[str, Field(description="Path of the server.json to write, outside any mod folder.")],
        name: Annotated[str, Field(description="Server name shown in the browser.")],
        scenario: Annotated[str, Field(description="Mission header to load, '{GUID}Missions/Name.conf'.")],
        max_players: Annotated[int, Field(ge=1, le=256)] = 8,
        port: Annotated[int, Field(ge=1, le=65535, description="Game port (bindPort and publicPort).")] = 2001,
        a2s_port: Annotated[int, Field(ge=1, le=65535, description="Steam query (A2S) port.")] = 17777,
        password: Annotated[str, Field(description="Join password (empty: none).")] = "",
        visible: Annotated[bool, Field(description="Show the server in the browser.")] = False,
    ) -> str:
        """Write a dedicated-server config (server.json) that runs one mod, its dependencies (with their
        versions) and one scenario, for a local test. Keys follow the BI wiki "Server Config" page. Refuses to
        write inside a mod folder (it would be published); an existing file is backed up first."""
        return write_server_config(project, output, name, scenario, max_players, port, a2s_port, password, visible)
