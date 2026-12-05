"""Block 4 (part 1): Workbench management — status, recent projects, handler scripts, launch, close.

wb_close only closes a Workbench started by wb_launch, and only the way its close button does
(WM_CLOSE): Workbench itself asks to save unsaved changes. It never kills a process.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Annotated

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from gdc_enfusion_mcp import config
from gdc_enfusion_mcp.workbench import local
from gdc_enfusion_mcp.workbench.client import NetApi, WorkbenchApiError, WorkbenchError, WorkbenchUnavailable

READ_ONLY = ToolAnnotations(read_only_hint=True, open_world_hint=False)
WRITES = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=True, open_world_hint=False)
DELETES = ToolAnnotations(read_only_hint=False, destructive_hint=True, idempotent_hint=True, open_world_hint=False)

PUBLISH_WARNING = "Remove them with wb_handlers_remove before publishing the mod."


def net_api() -> NetApi:
    host, port = config.net_api()
    return NetApi(host, port)


def probe(api: NetApi) -> dict:
    """Net API state: {'net_api': bool, 'projects': [...], 'handlers': bool, 'mode': str, 'error': str}."""
    out = {"net_api": False, "projects": [], "handlers": False, "mode": "", "error": ""}
    try:
        res = api.call("GetLoadedProjects", timeout=3)
        out["net_api"] = True
        # Answered by the Enfusion Blender Tools script LoadedProjects.c (base game).
        out["projects"] = res.get("Loaded Projects") or []
    except WorkbenchUnavailable:
        return out
    except WorkbenchError as e:
        out["error"] = f"GetLoadedProjects: {e}"
    try:
        res = api.call("GDC_EMCP_WB_Ping", timeout=3)
        out["net_api"] = True
        out["handlers"] = True
        out["mode"] = str(res.get("mode", ""))
    except WorkbenchApiError as e:
        if not e.missing_function:
            out["error"] = f"GDC_EMCP_WB_Ping: {e}"
    except WorkbenchError as e:
        out["error"] = out["error"] or f"GDC_EMCP_WB_Ping: {e}"
    return out


def _gproj(path: str) -> Path:
    p = Path(path)
    if p.suffix.lower() != ".gproj" or not p.is_file():
        raise ToolError(f"Not an existing .gproj file: {path}")
    return p


def status() -> str:
    procs = local.running_processes()
    host, port = config.net_api()
    p = probe(net_api())
    lines = ["Workbench process: " + (", ".join(f"{n} (pid {i})" for n, i in procs) if procs else "not running")]
    lines.append(f"Net API {host}:{port}: " + ("answering" if p["net_api"] else "not answering"))
    if p["projects"]:
        lines.append("Loaded projects: " + ", ".join(map(str, p["projects"])))
    if p["net_api"]:
        lines.append("GDC_EnfusionMCP handler scripts: " + (f"loaded (mode: {p['mode']})" if p["handlers"]
                                                       else "not loaded in the open project"))
    if p["error"]:
        lines.append(f"Note: {p['error']}")
    if procs and not p["net_api"]:
        lines.append("Workbench runs but its Net API does not answer: it may still be loading, be on its project "
                     "selection screen, or have the Net API disabled (File > Options > General > Net API).")
    return "\n".join(lines)


def recent() -> str:
    projects = local.recent_projects()
    if not projects:
        return f"No recent-projects list found in {local.profile_dir()}."
    lines = ["Workbench recent projects (most recent first):"]
    for p in projects:
        state = local.handlers_state(p.parent) if p.is_file() else None
        tag = "missing file" if state is None else f"handlers {state}"
        lines.append(f"  {p}  [{tag}]")
    return "\n".join(lines)


def handlers_install(gproj_path: str) -> str:
    gproj = _gproj(gproj_path)
    target, saved, n = local.install_handlers(gproj.parent)
    lines = [f"Installed {n} handler scripts in {target}."]
    if saved:
        lines.append(f"Previous content saved to {saved}.")
    lines.append(PUBLISH_WARNING)
    if local.running_processes():
        # Checked live on 07/11/2026: "Reload WB Scripts" recompiles the WorkbenchGame module, so
        # updated handlers take effect at once. It needs GDC_EMCP_WB_Reload to be loaded already.
        lines.append("Workbench is running: if it already had the handler scripts of this project loaded, "
                     "wb_reload(scripts='workbench') loads the new ones; otherwise save your work and restart "
                     "Workbench yourself.")
    return "\n".join(lines)


def handlers_remove(gproj_path: str) -> str:
    gproj = _gproj(gproj_path)
    if local.handlers_state(gproj.parent) == "absent":
        return f"No handler scripts in {local.handlers_dir(gproj.parent)}: nothing to remove."
    target, saved = local.remove_handlers(gproj.parent)
    return f"Removed {target} (saved to {saved})."


def launch(gproj_path: str, wait_seconds: int = 90) -> str:
    gproj = _gproj(gproj_path)
    procs = local.running_processes()
    if procs:
        raise ToolError("Workbench is already running (" + ", ".join(f"pid {i}" for _, i in procs) + "). "
                        "Close it first (wb_close if wb_launch started it, otherwise yourself).")
    handlers = local.handlers_state(gproj.parent)
    pid = local.launch(gproj, config.game_path())
    api, deadline, p = net_api(), time.monotonic() + wait_seconds, {}
    while time.monotonic() < deadline:
        time.sleep(3)
        p = probe(api)
        if p["net_api"] and (p["handlers"] or handlers == "absent"):
            break
    lines = [f"Started Workbench (pid {pid}) on {gproj}."]
    if not p.get("net_api"):
        lines.append(f"The Net API did not answer within {wait_seconds} s (still loading, or Net API disabled). "
                     "Check later with wb_status.")
    elif p["handlers"]:
        lines.append(f"Net API answering, handler scripts loaded (mode: {p['mode']}).")
    else:
        lines.append("Net API answering; handler scripts " + ("not installed in this mod (wb_handlers_install)."
                     if handlers == "absent" else "installed but not loaded yet: check the script compilation "
                     "in the Workbench console, then wb_status."))
    if handlers != "absent":
        lines.append(PUBLISH_WARNING)
    return "\n".join(lines)


# Title words of Workbench's main window (the module windows and dialogs are its other windows).
MAIN_WINDOW_WORDS = ("workbench", "resource manager")


def main_window(windows: list[tuple[int, str]]) -> tuple[int, str] | None:
    if len(windows) == 1:
        return windows[0]
    named = [w for w in windows if any(k in w[1].lower() for k in MAIN_WINDOW_WORDS)]
    return named[0] if len(named) == 1 else None


def close(wait_seconds: int = 60) -> str:
    procs = local.running_processes()
    if not procs:
        return "Workbench is not running."
    ours = local.launched()
    foreign = [p for _, p in procs if p not in ours]
    if foreign:
        raise ToolError("Workbench " + ", ".join(f"pid {p}" for p in foreign) + " was not started by wb_launch: "
                        "this tool does not close it. Close it yourself.")
    p = probe(net_api())
    mode = p["mode"] if p["handlers"] else ""
    lines = []
    for _, pid in procs:
        windows = local.top_windows(pid)
        target = main_window(windows)
        if target is None:
            raise ToolError(f"Cannot tell Workbench's main window (pid {pid}) among: "
                            + "; ".join(repr(t) for _, t in windows) + ". Nothing was closed: close it yourself.")
        local.request_close(target[0])
        lines.append(f"Asked Workbench (pid {pid}, window {target[1]!r}) to close, as its close button does.")
    deadline = time.monotonic() + wait_seconds
    left = procs
    while time.monotonic() < deadline:
        time.sleep(1)
        left = local.running_processes()
        if not left:
            break
    for _, pid in procs:
        if pid not in {q for _, q in left}:
            local.forget_launch(pid)
    if not left:
        lines.append("Workbench has closed.")
    else:
        lines.append(f"Still running after {wait_seconds} s: Workbench is probably asking whether to save "
                     "changes, or another dialog is open. Answer it in Workbench; nothing was forced.")
        if mode and mode != "no_world":
            lines.append(f"A world was open (mode: {mode}).")
    return "\n".join(lines)


def register(server: MCPServer) -> None:
    @server.tool(annotations=READ_ONLY)
    def wb_status() -> str:
        """Report Workbench state: running processes, whether the Net API answers, loaded projects,
        whether the GDC_EnfusionMCP handler scripts are loaded, and the editor mode. Changes nothing."""
        return status()

    @server.tool(annotations=READ_ONLY)
    def wb_recent_projects() -> str:
        """List Workbench's recent projects (.gproj paths, most recent first) with, for each, whether the
        GDC_EnfusionMCP handler scripts are installed in that mod (absent / current / different)."""
        return recent()

    @server.tool(annotations=WRITES)
    def wb_handlers_install(
        gproj_path: Annotated[str, Field(description="Path of the mod's .gproj file.")],
    ) -> str:
        """Copy the GDC_EnfusionMCP handler scripts (Net API handlers used by the wb_* tools) into
        <mod>/Scripts/WorkbenchGame/GDC_EnfusionMCP/, replacing any previous copy after a backup.

        They compile when Workbench opens the project; a running Workbench must be
        restarted by the user. They must be removed before publishing.
        """
        return handlers_install(gproj_path)

    @server.tool(annotations=DELETES)
    def wb_handlers_remove(
        gproj_path: Annotated[str, Field(description="Path of the mod's .gproj file.")],
    ) -> str:
        """Delete <mod>/Scripts/WorkbenchGame/GDC_EnfusionMCP/ (after a backup), and WorkbenchGame/ if it is
        left empty. Do this before publishing the mod."""
        return handlers_remove(gproj_path)

    @server.tool(annotations=WRITES)
    def wb_launch(
        gproj_path: Annotated[str, Field(description="Path of the .gproj to open (see wb_recent_projects).")],
        wait_seconds: Annotated[int, Field(ge=0, le=300, description="How long to wait for the Net API.")] = 90,
    ) -> str:
        """Start Workbench on one project and wait for its Net API. Refuses if Workbench is already
        running. Does not install the handler scripts."""
        return launch(gproj_path, wait_seconds)

    @server.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False, open_world_hint=False))
    def wb_close(
        wait_seconds: Annotated[int, Field(ge=5, le=300, description="How long to wait for Workbench to exit.")] = 60,
    ) -> str:
        """Close a Workbench that wb_launch started, as its close button does: Workbench itself asks to save
        unsaved changes, and the tool never kills it. Refuses a Workbench started otherwise (by the user).
        Say so when closing it."""
        return close(wait_seconds)
