"""Mod-level tools: Workshop identity of a mod (workshop_info), local server config (server_config)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Annotated, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from gdc_enfusion_mcp import config
from gdc_enfusion_mcp.backup import backup
from gdc_enfusion_mcp.formats import enfusion_text
from gdc_enfusion_mcp.game import data
from gdc_enfusion_mcp.game.addons import dependency_closure, known_addons, read_gproj
from gdc_enfusion_mcp.tools import logs
from gdc_enfusion_mcp.tools.project import Project, _metas, meta_info, project_dir
from gdc_enfusion_mcp.workbench import local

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


PLATFORMS = ("PC", "PC_WB", "HEADLESS", "XBOX_ONE", "PS4")


def build_command(exe: Path, gproj: Path, addon_id: str, platform: str, output: Path, filter_path: str | None) -> list[str]:
    """Command line of a data build (BI docs, "Command line interface (CLI)", module ResourceManager):
    -builddata <Platform> <TargetFolder> [AddonName]; -loadBuiltData loads each built resource and logs its
    errors. Workbench exits by itself when the build is done (BI wiki, Startup Parameters, -buildData).
    No -exitAfterInit: it stops Workbench right after the "Analyzing files" step, before anything is built
    (seen on 22/11/2026: only addon.gproj and a 32-byte resourceDatabase.rdb in the output)."""
    cmd = [str(exe), "-gproj", str(gproj), "-wbModule=ResourceManager",
           "-builddata", platform, str(output), addon_id, "-loadBuiltData"]
    if filter_path:
        cmd += ["-filterPath", filter_path]
    return cmd


def scan_build_log(text: str, addon_id: str) -> tuple[list[str], list[str], int]:
    """Errors, warnings about the addon, and count of skipped lines of the shutdown 'Resource leaks'
    report (see logs.LEAKS_HEADER)."""
    errors, warnings, leaks, in_leaks = [], [], 0, False
    for line in text.splitlines():
        if logs.LEAKS_HEADER in line:
            in_leaks = True
            continue
        if in_leaks:
            if "(E)" in line and logs.is_leak_entry(line.split("(E):", 1)[1].strip()):
                leaks += 1
                continue
            in_leaks = False
        if "(E)" in line:
            errors.append(line.strip())
        elif "(W)" in line and addon_id.lower() in line.lower():
            warnings.append(line.strip())
    return errors, warnings, leaks


def _new_log_dir(before: set[Path]) -> Path | None:
    logs = local.profile_dir().parent / "logs"
    new = [d for d in logs.glob("logs_*") if d.is_dir() and d not in before]
    return max(new, key=lambda d: d.stat().st_mtime) if new else None


def build(project: str, output: str, platform: str = "PC", filter_path: str | None = None,
          timeout_minutes: int = 20) -> str:
    import subprocess
    import time

    root = project_dir(project).resolve()
    gproj = gproj_of(root)
    gp = read_gproj(gproj)
    if gp is None or not gp.id:
        raise ToolError("The mod's .gproj has no ID.")
    for d in local.installed_handler_dirs(root):
        raise ToolError(f"GDC_EnfusionMCP handler scripts are installed in {d}: they would be "
                        "packed with the mod. Remove them with wb_handlers_remove first.")
    out = Path(output).resolve()
    for d in [root] + [p.resolve() for p in local.project_dirs().values()]:
        if out == d or d in out.parents:
            raise ToolError(f"Refusing to build into a mod folder ({d}): the output would be packed with the mod.")
    if out.exists() and any(out.iterdir()):
        raise ToolError(f"{out} is not empty: give an empty or new folder (the build overwrites its content).")
    running = local.running_processes()
    if running:
        raise ToolError("Workbench is running (" + ", ".join(f"pid {p}" for _, p in running) + "). A build starts a "
                        "second Workbench on the same resource database: close Workbench first.")
    exe = local.find_exe()
    if exe is None:
        raise ToolError(f"{local.EXE_NAME} not found under {local.tools_path()} (set ENFUSION_WORKBENCH_PATH).")
    out.mkdir(parents=True, exist_ok=True)
    logs = local.profile_dir().parent / "logs"
    before = set(logs.glob("logs_*")) if logs.is_dir() else set()
    cmd = build_command(exe, gproj, gp.id, platform, out, filter_path)
    start = time.monotonic()
    proc = subprocess.Popen(cmd, cwd=str(config.game_path()), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        code = proc.wait(timeout=timeout_minutes * 60)
        timed_out = False
    except subprocess.TimeoutExpired:
        proc.kill()  # the headless instance this tool started, never a Workbench of the user
        code, timed_out = None, True
    elapsed = time.monotonic() - start
    log_dir = _new_log_dir(before)
    errors, warnings, leaks = [], [], 0
    if log_dir and (log_dir / "console.log").is_file():
        errors, warnings, leaks = scan_build_log(
            (log_dir / "console.log").read_text(encoding="utf-8", errors="replace"), gp.id)
    files = sum(1 for f in out.rglob("*") if f.is_file())
    status = ("TIMEOUT: the build instance was stopped" if timed_out
              else "SUCCESS" if code == 0 and not errors else f"FAILED (exit code {code}, {len(errors)} errors in the log)")
    lines = [f"Build of {gp.id} ({platform}): {status} in {elapsed:.0f} s",
             f"Output: {out} ({files} files)", "Command: " + " ".join(f'"{c}"' if " " in c else c for c in cmd),
             f"Log: {log_dir or 'no new Workbench log found'}"]
    if leaks:
        lines.append(f"Not counted as errors: {leaks} 'Resource leaks' lines that Workbench logs as (E) when it exits.")
    if errors:
        lines += ["", f"Errors ({len(errors)}):"] + [f"  {e}" for e in errors[:60]]
        if len(errors) > 60:
            lines.append(f"  ... and {len(errors) - 60} more (see the log)")
    if warnings:
        lines += ["", f"Warnings about {gp.id} ({len(warnings)}):"] + [f"  {w}" for w in warnings[:30]]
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

    @server.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=False))
    def mod_build(
        project: Project,
        output: Annotated[str, Field(description="Empty or new folder for the built data, outside any mod folder.")],
        platform: Annotated[Literal[PLATFORMS], Field(description="Target platform.")] = "PC",  # type: ignore[valid-type]
        filter_path: Annotated[str | None, Field(description="Build only this folder or file of the mod.")] = None,
        timeout_minutes: Annotated[int, Field(ge=1, le=240)] = 20,
    ) -> str:
        """Build a mod's data with a headless Workbench (ResourceManager -builddata, -loadBuiltData) and report
        the errors of its log. Refuses if Workbench is already running (close it first). Stops only the
        instance it started, and only after timeout_minutes."""
        return build(project, output, platform, filter_path, timeout_minutes)
