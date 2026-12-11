"""Server configuration, read from environment variables."""

from __future__ import annotations

import os
from pathlib import Path

DEFAULT_GAME_PATH = r"C:\Program Files (x86)\Steam\steamapps\common\Arma Reforger"


# Wiki and API data are not shipped with the server (BI's content): each user generates them, in
# <ENFUSION_DATA_DIR or %LOCALAPPDATA%/gdc-enfusion-mcp/data>/{api,wiki}, with gdc-enfusion-mcp-api-scrape
# (docs of Arma Reforger Tools + game scripts) and gdc-enfusion-mcp-wiki-convert (a BI wiki export).
API_SCRAPE_HINT = ("generate it with `gdc-enfusion-mcp-api-scrape` (or `python -m gdc_enfusion_mcp.api_scrape`): it reads "
                   "the docs of Arma Reforger Tools and the game's scripts, in a few minutes")
WIKI_HINT = ("`gdc-enfusion-mcp-api-scrape` adds the engine docs pages; the BI wiki pages come from a wiki export, "
             "converted with `gdc-enfusion-mcp-wiki-convert <export.xml>`")


def default_data_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    return Path(base) / "gdc-enfusion-mcp" / "data"


def game_path() -> Path:
    """Arma Reforger install directory (ENFUSION_GAME_PATH overrides the Steam default)."""
    return Path(os.environ.get("ENFUSION_GAME_PATH", DEFAULT_GAME_PATH))


def documents_dir() -> Path:
    """The user's Documents folder as Windows knows it (FOLDERID_Documents), so a folder moved by
    OneDrive or by hand is followed; ~/Documents elsewhere or if the lookup fails."""
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        import uuid

        class GUID(ctypes.Structure):
            _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                        ("Data4", ctypes.c_ubyte * 8)]

        fid = uuid.UUID("{FDD39AD0-238F-46AF-ADB4-6C85480369C7}")  # FOLDERID_Documents
        guid = GUID(fid.fields[0], fid.fields[1], fid.fields[2], (ctypes.c_ubyte * 8)(*fid.bytes[8:]))
        out = ctypes.c_wchar_p()
        try:
            shell32 = ctypes.windll.shell32
            if shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(out)) == 0 and out.value:
                return Path(out.value)
        except (OSError, AttributeError):
            pass
        finally:
            if out:
                ctypes.windll.ole32.CoTaskMemFree(out)
    return Path.home() / "Documents"


def workbench_profile() -> Path:
    """Workbench profile folder, holding addons/, logs/ and profile/
    (ENFUSION_WORKBENCH_PROFILE overrides <Documents>/My Games/ArmaReforgerWorkbench)."""
    env = os.environ.get("ENFUSION_WORKBENCH_PROFILE")
    return Path(env) if env else documents_dir() / "My Games" / "ArmaReforgerWorkbench"


def game_profile() -> Path:
    """Game profile folder, holding addons/ (ENFUSION_GAME_PROFILE overrides <Documents>/My Games/ArmaReforger)."""
    env = os.environ.get("ENFUSION_GAME_PROFILE")
    return Path(env) if env else documents_dir() / "My Games" / "ArmaReforger"


def net_api() -> tuple[str, int]:
    """Workbench Net API address (ENFUSION_WORKBENCH_HOST / ENFUSION_WORKBENCH_PORT override)."""
    return os.environ.get("ENFUSION_WORKBENCH_HOST", "127.0.0.1"), int(os.environ.get("ENFUSION_WORKBENCH_PORT", "5775"))


def project_parent_dirs() -> list[Path]:
    """Folders of local projects, like the game's -addonsDir: each subfolder holding a .gproj is a project
    (ENFUSION_PROJECT_DIRS, folders separated by os.pathsep; none by default)."""
    return [Path(p.strip()) for p in os.environ.get("ENFUSION_PROJECT_DIRS", "").split(os.pathsep) if p.strip()]


def snapshot_dir() -> Path:
    """Kept copies of downloaded mods (addon_snapshot), outside the mods (ENFUSION_SNAPSHOT_DIR overrides)."""
    env = os.environ.get("ENFUSION_SNAPSHOT_DIR")
    if env:
        return Path(env)
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    return Path(base) / "gdc-enfusion-mcp" / "snapshots"


def data_dir() -> Path:
    """Generated data directory holding api/ and wiki/ (ENFUSION_DATA_DIR overrides the default)."""
    env = os.environ.get("ENFUSION_DATA_DIR")
    return Path(env) if env else default_data_dir()
