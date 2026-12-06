"""Local side of Workbench: executable, running process, recent projects, handler scripts.

Handler scripts (handlers/*.c, Enforce NetApiHandler classes) come from the TS
server (enfusion-mcp, commit 02673e2). They only work when compiled inside the
project Workbench has open, so they are copied into
<mod>/Scripts/WorkbenchGame/GDC_EnfusionMCP/ and must be removed before publishing.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from gdc_enfusion_mcp import config
from gdc_enfusion_mcp.backup import backup

EXE_NAME = "ArmaReforgerWorkbenchSteamDiag.exe"
HANDLER_DIR = Path(__file__).parent / "handlers"
HANDLER_SUBPATH = Path("Scripts") / "WorkbenchGame" / "GDC_EnfusionMCP"
# Former install folder (before the GDC_ prefix, 07/11/2026): still detected and removed.
LEGACY_SUBPATHS = (Path("Scripts") / "WorkbenchGame" / "EnfusionMCP",)
TOOLS_APP_ID = "1874910"  # Steam app id of Arma Reforger Tools
DEFAULT_TOOLS_PATH = r"C:\Program Files (x86)\Steam\steamapps\common\Arma Reforger Tools"


def tools_path() -> Path:
    return Path(os.environ.get("ENFUSION_WORKBENCH_PATH", DEFAULT_TOOLS_PATH))


def find_exe() -> Path | None:
    root = tools_path()
    for p in (root / "Workbench" / EXE_NAME, root / EXE_NAME):
        if p.is_file():
            return p
    return None


def running_processes() -> list[tuple[str, int]]:
    """(image name, pid) of running Workbench processes (Windows tasklist)."""
    try:
        out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True,
                             encoding="mbcs", errors="replace", timeout=15).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    procs = []
    for line in out.splitlines():
        parts = [p.strip('"') for p in line.split('","')]
        if len(parts) >= 2 and parts[0].lower().startswith("armareforgerworkbench"):
            procs.append((parts[0], int(parts[1]) if parts[1].isdigit() else -1))
    return procs


def profile_dir() -> Path:
    return Path.home() / "Documents" / "My Games" / "ArmaReforgerWorkbench" / "profile"


def recent_projects() -> list[Path]:
    """Workbench's recent-projects list (most recent first), from profile/.projectList_app1874910_*.conf."""
    lists = sorted(profile_dir().glob(f".projectList_app{TOOLS_APP_ID}_*.conf"),
                   key=lambda p: p.stat().st_mtime, reverse=True)
    if not lists:
        return []
    text = lists[0].read_text(encoding="utf-8", errors="replace")
    return [Path(m) for m in re.findall(r'FilePath\s+"([^"]+)"', text)]


def local_projects() -> list[Path]:
    """.gproj of the local projects: Workbench's recent projects first, then the projects found in the
    ENFUSION_PROJECT_DIRS folders (each subfolder holding a .gproj, like the game's -addonsDir)."""
    out = list(recent_projects())
    for parent in config.project_parent_dirs():
        if not parent.is_dir():
            continue
        for d in sorted(p for p in parent.iterdir() if p.is_dir()):
            gproj = next(iter(sorted(d.glob("*.gproj"))), None)
            if gproj and gproj not in out:
                out.append(gproj)
    return out


def project_dirs() -> dict[str, Path]:
    """Project ID (gproj ID, as GetLoadedProjects reports it) -> project directory, from the local projects
    (recent projects first)."""
    out: dict[str, Path] = {}
    for gproj in local_projects():
        try:
            m = re.search(r'^\s*ID\s+"([^"]+)"', gproj.read_text(encoding="utf-8", errors="replace"), re.M)
        except OSError:
            continue
        if m:
            out.setdefault(m.group(1), gproj.parent)
    return out


def handler_files() -> list[Path]:
    return sorted(HANDLER_DIR.glob("*.c"))


def handlers_dir(mod_dir: Path) -> Path:
    return Path(mod_dir) / HANDLER_SUBPATH


def installed_handler_dirs(mod_dir: Path) -> list[Path]:
    """Handler folders present in the mod: the current one and any former one."""
    return [d for d in (Path(mod_dir) / s for s in (HANDLER_SUBPATH, *LEGACY_SUBPATHS)) if d.exists()]


def handlers_state(mod_dir: Path) -> str:
    """'absent', 'current' (same files as bundled, no former folder) or 'different'."""
    d = handlers_dir(mod_dir)
    present = installed_handler_dirs(mod_dir)
    if not present:
        return "absent"
    if present != [d]:
        return "different"  # a former folder is still there
    installed = {p.name: p.read_bytes() for p in d.glob("*.c")}
    bundled = {p.name: p.read_bytes() for p in handler_files()}
    return "current" if installed == bundled else "different"


def install_handlers(mod_dir: Path) -> tuple[Path, Path | None, int]:
    """Copy the handler scripts into the mod. Returns (target dir, backup folder, file count)."""
    mod_dir = Path(mod_dir)
    target = handlers_dir(mod_dir)
    present = installed_handler_dirs(mod_dir)
    saved = backup(present, "handlers_install") if present else None
    for d in present:  # the current copy and any former folder, so that only one set is loaded
        shutil.rmtree(d)
    target.mkdir(parents=True)
    files = handler_files()
    for f in files:
        shutil.copy2(f, target / f.name)
    return target, saved, len(files)


def remove_handlers(mod_dir: Path) -> tuple[Path, Path | None]:
    """Delete <mod>/Scripts/WorkbenchGame/GDC_EnfusionMCP and any former handler folder (after a backup),
    and WorkbenchGame if left empty."""
    target = handlers_dir(Path(mod_dir))
    present = installed_handler_dirs(mod_dir)
    saved = backup(present, "handlers_remove") if present else None
    for d in present:
        shutil.rmtree(d)
        parent = d.parent
        if parent.is_dir() and not any(parent.iterdir()):
            parent.rmdir()
    return target, saved


def launch(gproj: Path, game_dir: Path) -> int:
    """Start Workbench on a project (detached). Returns the process id."""
    exe = find_exe()
    if exe is None:
        raise FileNotFoundError(f"{EXE_NAME} not found under {tools_path()} (set ENFUSION_WORKBENCH_PATH).")
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    # The game directory as working directory lets Workbench resolve the base game addons.
    proc = subprocess.Popen([str(exe), "-gproj", str(gproj)], cwd=str(game_dir) if game_dir.is_dir() else None,
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            creationflags=flags, close_fds=True)
    record_launch(proc.pid, gproj)
    return proc.pid


# Workbench instances started by wb_launch, kept on disk so that wb_close still knows them after a
# server restart. Only these may be closed by wb_close.
def launch_record_path() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    return Path(base) / "gdc-enfusion-mcp" / "launched_workbench.json"


def launched() -> dict[int, str]:
    """pid -> .gproj of the Workbench instances started by wb_launch (stale pids included)."""
    try:
        data = json.loads(launch_record_path().read_text(encoding="utf-8"))
        return {int(k): str(v) for k, v in data.items()}
    except (OSError, ValueError, AttributeError):
        return {}


def _save_launched(data: dict[int, str]) -> None:
    path = launch_record_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({str(k): v for k, v in data.items()}, indent=1), encoding="utf-8")


def record_launch(pid: int, gproj: Path) -> None:
    running = {p for _, p in running_processes()}
    data = {k: v for k, v in launched().items() if k in running}  # drop the pids of closed instances
    data[pid] = str(gproj)
    _save_launched(data)


def forget_launch(pid: int) -> None:
    data = launched()
    if data.pop(pid, None) is not None:
        _save_launched(data)


def top_windows(pid: int) -> list[tuple[int, str]]:
    """(handle, title) of the visible, unowned top-level windows of a process (Windows only)."""
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.GetWindow.restype = wintypes.HWND
    found: list[tuple[int, str]] = []
    proc_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def visit(hwnd, _):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user32.IsWindowVisible(hwnd) and not user32.GetWindow(hwnd, 4):  # GW_OWNER
            buf = ctypes.create_unicode_buffer(512)
            user32.GetWindowTextW(hwnd, buf, 512)
            found.append((int(hwnd), buf.value))
        return True

    user32.EnumWindows(proc_type(visit), 0)
    return found


def request_close(hwnd: int) -> bool:
    """Post WM_CLOSE to a window: the same request as its close button. The application decides (it may ask
    to save changes); nothing is forced."""
    import ctypes

    return bool(ctypes.WinDLL("user32").PostMessageW(hwnd, 0x0010, 0, 0))  # WM_CLOSE
